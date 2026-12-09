"""Local launcher for the aRRIe-import-playlist workflow."""
from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path
import xml.etree.ElementTree as ET

import dj_playlist_batch as batch
import dj_workflow as dj
import dj_zip_intake as zip_intake

DEFAULT_SOURCE = dj.configured_path('inbox',Path.home()/'Music/Playlist imports')
DEFAULT_COLLECTION = dj.configured_path('collection','/Volumes/DJ Music/Traktor/collection.nml')
DEFAULT_FOLDER = '01-2026'
SKIP = {'already_imported', 'covered_by_existing', 'duplicate_export'}
WORK_FOLDER = 'Traktor Import Work'


def active_job(state):
    pointer = state/'active.json'
    if not pointer.exists():
        return None
    job = Path(dj.load(pointer)['job']).resolve()
    dj.require(job.is_relative_to(state.resolve()) and (job/'starter.json').is_file(),
               'Active job points outside the starter folder or is incomplete')
    return job


def optional(job, name):
    path = job/name
    return path if path.is_file() else None


def show(job):
    if job is None:
        print('No active batch.')
        return
    print(f'Batch reports: {job}')
    path = job/'batch.json'
    if not path.is_file():
        print('Intake has not finished. Choose Resume.')
        return
    state = dj.load(path)
    progress = {}
    for name in ('validation.json','preparation.json'):
        report = job/name
        if report.is_file():
            progress.update({r['name']:r['status'] for r in dj.load(report)['playlists']})
    receipt = job/'traktor-import.json'
    verified = batch.verify_current_install(receipt) if receipt.exists() else None
    if verified:
        progress.update({name:'saved_collection_verified' for name in verified['playlists']})
    for p in state['playlists']:
        print(f"  {p['name']}: {progress.get(p['name'],p['status']).replace('_', ' ')}")
    print(f"PN/MIK folder ({len(state['files'])} files at staging): {state['staging']}")
    if verified:
        print(json.dumps(verified,ensure_ascii=False,indent=2))


@contextmanager
def work_scratch(config):
    setting = 'DJ_ARRIE_INTAKE_SCRATCH'
    previous = os.environ.get(setting)
    if config.get('input'):
        work = Path(config['work'])
        work.mkdir(parents=True,exist_ok=True)
        os.environ[setting] = str(work)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop(setting,None)
        else:
            os.environ[setting] = previous


def run_intake(job, config, *, progress=None):
    if config.get('archives') and not config['sources']:
        config['sources'] = zip_intake.prepare(job,config['archives'],find_exports,progress,work=config['work'])
        dj.write(job/'starter.json',config)
    with work_scratch(config):
        plan = batch.batch_stage(config['sources'], job, config['work'], config['library'],
                                 config['collection'], optional(job, 'exclusions.json'), progress=progress)
    show(job)
    if plan['files']:
        print('Run Platinum Notes, then Mixed In Key on the files in songs-list. Choose Resume when done.')
        return Path(plan['staging'])
    if all(p['status'] in SKIP for p in plan['playlists']):
        dj.write(job/'nothing-to-import.json', {'status':'already_covered'})
        print('These exports are already covered by the saved collection.')
    else:
        print('No audio needs processing. Choose Resume to prepare the playlists or see what needs review.')
    return None


def find_exports(root):
    root = Path(root)
    return sorted({str(p.parents[2]) for p in root.rglob('export.pdb')
                   if WORK_FOLDER not in p.relative_to(root).parts
                   if p.parent.name.casefold()=='rekordbox' and p.parent.parent.name.casefold()=='pioneer'})


def complete(job):
    if (job/'nothing-to-import.json').is_file():
        return True
    receipt = job/'traktor-import.json'
    if not receipt.is_file():
        return False
    try:
        batch.verify_current_install(receipt)
    except (OSError, ValueError, KeyError, ET.ParseError):
        return False
    return True


def start(args, state, *, ask=input, progress=None):
    state = Path(state).resolve()
    previous = active_job(state)
    if previous is not None:
        dj.require(complete(previous), 'An active batch is unfinished. Choose Resume.')
    root = Path(args.source).expanduser().resolve()
    work = Path(args.work).expanduser().resolve() if args.work else root
    dj.require(root.is_dir() and work.is_dir(), 'The source and staging folders must exist.')
    archives = getattr(args,'archives',None)
    if archives is None:
        archives = zip_intake.discover(root)
    src = [] if archives else getattr(args,'exports',None) or find_exports(root)
    dj.require(src or archives, f'No Pioneer ZIPs or unpacked exports found in {root}')
    if archives:
        work = root
    dj.require(not (work/'songs-list').exists(), 'A songs-list already exists. Finish or clear that staging folder before starting another batch.')
    folder = args.folder or ask(f'Traktor destination [{DEFAULT_FOLDER}]: ').strip() or DEFAULT_FOLDER
    collection = Path(args.collection).expanduser().resolve()
    batch.folder_for(ET.parse(collection).getroot(), folder)
    job = state/('batch-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    config = {'sources':src,'work':str(work),'library':str(Path(args.library).expanduser().resolve()),
              'collection':str(collection),'folder':folder,'input':str(root),
              'archives':list(map(str,archives))}
    dj.write(job/'starter.json',config)
    dj.write(state/'active.json',{'job':str(job)})
    return run_intake(job,config,progress=progress)


def offer_mik_exceptions(job, report, ask):
    exceptions = []
    for playlist in report['playlists']:
        problems = [p for p in playlist.get('problems',[]) if p['reason']=='MIK comment missing; manual MIK or explicit exception required']
        if not problems:
            continue
        rows = {r['track_id']:r for r in dj.load(Path(playlist['job'])/'manifest.json')['tracks']}
        for p in problems:
            r=rows[p['track_id']]
            if ask(f"Import '{r['title']}' with its MIK comment blank? [y/N]: ").strip().lower()=='y':
                exceptions.append(dict(playlist=playlist['name'],track_id=r['track_id'],
                                       source_sha256=r['source_sha256'],action='allow_missing_mik',
                                       reason='Approved in the playlist starter'))
    if exceptions:
        path = job/'mik-approvals.json'
        prior = dj.load(path) if path.is_file() else []
        dj.write(path,prior+exceptions)
    return bool(exceptions)


def resume(job, *, ask=input, prepare_only=False, progress=None):
    dj.require(job is not None, 'Start a batch first.')
    config = dj.load(job/'starter.json')
    path = job/'batch.json'
    if not path.exists() or dj.load(path)['status']=='staging_planned':
        return run_intake(job,config,progress=progress)
    manifest = dj.load(path)
    receipt = job/'traktor-import.json'
    if receipt.is_file():
        saved=dj.load(receipt)
        if dj.sha(config['collection']) == saved['before_sha256'] and saved.get('created_playlists'):
            dj.require(batch.app_closed(), 'Quit Traktor before resuming installation.')
            batch.install(batch.nmls_for_batch(job),config['collection'],config['folder'],receipt,progress=progress)
        show(job)
        return
    if (job/'nothing-to-import.json').is_file():
        show(job)
        print('No new playlists to import.')
        return
    if manifest['files'] and not (job/'validation.json').exists():
        print('Validating the manual PN/MIK results in songs-list.')
    with work_scratch(config):
        valid = batch.batch_validate(job, optional(job,'mik-approvals.json'),progress=progress)
        if offer_mik_exceptions(job,valid,ask):
            valid = batch.batch_validate(job, optional(job,'mik-approvals.json'),progress=progress)
    blockers = [r for r in valid['playlists'] if r.get('problems') or r['status']=='review_revision']
    if blockers:
        print(json.dumps(blockers,indent=2,ensure_ascii=False))
        print(f"Review: {job/'validation.json'}")
        return
    with work_scratch(config):
        report=batch.prepare_batch(job,config['library'],config['collection'],optional(job,'consolidation-decisions.json'),progress=progress)
    pending=[p for p in report['playlists'] if p['status'] not in SKIP | {'audio_prepared'}]
    if pending:
        print(json.dumps(pending,indent=2,ensure_ascii=False))
        print(f"Review: {job/'preparation.json'}")
        return
    if prepare_only:
        return
    if not batch.app_closed():
        print('Preparation is complete. Quit Traktor and choose Resume to install.')
        return
    result=batch.install(batch.nmls_for_batch(job),config['collection'],config['folder'],receipt,progress=progress)
    print(json.dumps(result,indent=2,ensure_ascii=False))
    print('Import complete. We recommend opening Traktor and spot-checking playback, cues, loops and beatgrids.')


def confirm(job, notes):
    dj.require(job is not None, 'No active batch.')
    receipt=job/'traktor-import.json'
    batch.verify_install(receipt)
    dj.require(notes.strip(), 'Enter the tracks and playback checks you performed.')
    saved=dj.load(receipt)
    saved['manual_check']={'status':'confirmed_by_user','notes':notes}
    dj.write(receipt,saved)
    show(job)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',nargs='?',choices=('start','resume','status','confirm','open-songs-list'))
    parser.add_argument('--source',default=str(DEFAULT_SOURCE))
    parser.add_argument('--work',help='Optional location for songs-list; defaults to the source folder')
    parser.add_argument('--folder',help=f'Traktor destination; default {DEFAULT_FOLDER}')
    parser.add_argument('--collection',default=str(DEFAULT_COLLECTION))
    parser.add_argument('--library',default=str(dj.DEFAULT_LIBRARY))
    parser.add_argument('--state',default=str(dj.DEFAULT_PROJECT/'output/playlist-starter'))
    parser.add_argument('--notes')
    args=parser.parse_args()
    state=Path(args.state).expanduser().resolve()
    try:
        action=args.action
        if action is None:
            print('aRRIe-import-playlist')
            print('1  Start batch\n2  Resume after PN/MIK\n3  Show status\n4  Open songs-list')
            action=dict(zip('1234',('start','resume','status','open-songs-list'))).get(input('Choose 1–4: ').strip())
            if action is None:
                return
        job=active_job(state)
        if action=='start':
            start(args,state,ask=input if args.action is None else (lambda _:DEFAULT_FOLDER))
        elif action=='resume':
            resume(job,ask=input if args.action is None else (lambda _:''))
        elif action=='status':
            show(job)
        elif action=='confirm':
            confirm(job,args.notes or input('Which tracks did you check in Traktor, and what passed? '))
        else:
            dj.require(job is not None, 'No active batch.')
            staging=Path(dj.load(job/'batch.json')['staging'])
            dj.require(staging.is_dir(), ('songs-list is missing', staging))
            subprocess.run(['open',str(staging)],check=True)
    except (ValueError,OSError,EOFError) as error:
        parser.exit(1,message=f'{error}\n')


if __name__=='__main__':
    main()
