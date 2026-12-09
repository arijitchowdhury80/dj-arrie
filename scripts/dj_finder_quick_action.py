"""Native Finder prompts for the paused playlist pipeline."""
from __future__ import annotations

import argparse
from contextlib import contextmanager, redirect_stdout
import fcntl
import json
from pathlib import Path
import subprocess
import tempfile
import time
import uuid
from types import SimpleNamespace
import xml.etree.ElementTree as ET
from install_dj_finder_action import DIALOG_APP

import dj_playlist_batch as batch
import dj_playlist_starter as starter
import dj_workflow as dj
import dj_zip_intake as zip_intake

TITLE = 'Import to Traktor'
DEFAULT_STATE = dj.DEFAULT_PROJECT/'output/playlist-starter'

class Dialogs:
    def __init__(self):
        self.directory = None
        self.session_parent = None
        self.process = None
        self.activity = None
        self.last_update = 0.0
        self.groups = {}
        self.stage = 1

    def publish(self, **fields):
        dj.require(DIALOG_APP.is_dir(), 'The Finder dialog helper is missing. Reinstall the Finder Quick Action.')
        if self.directory is None:
            self.directory = tempfile.TemporaryDirectory(prefix='.arrie-import-window-',dir=self.session_parent)
        root = Path(self.directory.name)
        request_id = uuid.uuid4().hex
        dj.write(root/'request.json',dict(requestID=request_id,stage=self.stage,
                                         groups=list(self.groups.values()),**fields))
        if self.process is None or self.process.poll() is not None:
            command = ['/usr/bin/open','-n','-W',str(DIALOG_APP),'--args','--session',str(root)]
            self.process = subprocess.Popen(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return root/f'{request_id}.json'

    def ask(self, message, buttons, answer=None, folders=None, selection=None, *, heading=None, sections=None, default=None):
        response = self.publish(title=heading or TITLE,message=message,buttons=buttons,answer=answer,
                                folders=folders,selection=selection,sections=sections,defaultButton=default)
        while not response.exists():
            if self.process.poll() is not None:
                return {}
            time.sleep(.08)
        result = dj.load(response)
        if self.activity:
            self.publish_activity()
        return result

    def close(self):
        if self.directory is None:
            return
        self.directory.cleanup()
        if self.process:
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass

    def open(self, folder):
        subprocess.run(['/usr/bin/open',str(folder)],check=True)

    def trash(self, folder):
        executable = DIALOG_APP/'Contents/MacOS/aRRIeImportDialog'
        result = subprocess.run([str(executable),'--trash-reviewed',str(folder)],
                                capture_output=True,text=True)
        dj.require(result.returncode==0, result.stderr.strip() or f'Could not move {folder.name} to Trash.')

    def set_group(self, key, title, items, *, green=False, expanded=False):
        self.groups[key] = dict(id=key,title=title,items=items,green=green,expanded=expanded)

    def publish_activity(self):
        self.publish(title=self.activity['title'],message=self.activity['message'],buttons=[],
                     workDone=self.activity.get('done'),workTotal=self.activity.get('total'))
        self.last_update = time.monotonic()

    def on_progress(self, *, title, message, done=None, total=None, group=None):
        self.activity = dict(title=title,message=message,done=done,total=total)
        if group:
            key, label, item = group
            if key not in self.groups:
                self.set_group(key,label,[],green=key=='reuse',expanded=key=='new')
            self.groups[key]['items'].extend(item if isinstance(item,list) else [item])
        if not total or done in (0,total) or time.monotonic()-self.last_update >= .18:
            self.publish_activity()

    @contextmanager
    def progress(self, message):
        self.on_progress(title=message,message='')
        try:
            yield
        finally:
            self.activity = None


def belongs(selected, config, data=None):
    roots = [Path(config['work']).resolve(),*(Path(p).resolve() for p in config['sources'])]
    if config.get('input'):
        roots.append(Path(config['input']).resolve())
    if data:
        roots.append(Path(data['staging']).resolve())
    return selected in roots


def report_text(report):
    lines=[]
    for p in report.get('playlists',[]):
        status = {'awaiting_manual_pn_mik':'Waiting for PN and MIK',
                  'ready_for_promotion':'Audio and MIK verified','blocked':'Needs review',
                  'pending_duplicate_decisions':'Existing recording needs review',
                  'audio_prepared':'Ready to import'}.get(p['status'],p['status'].replace('_',' '))
        line=f"{p['name']} · {status}"
        if p.get('original_slots') is not None:
            line+=f" ({p['original_slots']} tracks)"
        lines.append(line)
        lines.extend(f"• {x.get('title') or 'Track '+str(x.get('track_id',''))}: {x.get('reason','Review')}"
                     for x in p.get('problems',[]))
    return '\n'.join(lines[:12])+('\nMore details in the batch report.' if len(lines)>12 else '')


def after_intake(job, ui):
    plan = dj.load(job/'batch.json')
    restore_track_lists(plan,ui)
    if (job/'nothing-to-import.json').is_file():
        already_covered(job,ui)
    else:
        continue_selected(job,ui)


def restore_track_lists(plan, ui):
    group = getattr(ui,'set_group',None)
    if not group:
        return
    reused, review, playlists, source_tracks = [], [], [], []
    titles_by_staged_path = {}
    for playlist in plan['playlists']:
        playlists.append(f"{playlist['name']} · {playlist['original_slots']} tracks")
        if not playlist.get('job'):
            continue
        child = Path(playlist['job'])
        source_list = child/'source-playlist.json'
        manifest = dj.load(child/'manifest.json')
        for row in dj.load(source_list)['tracks'] if source_list.is_file() else manifest['tracks']:
            source_tracks.append(f"{row['title'].strip()} · {playlist['name']} · Track {row['order']}")
        for row in manifest['tracks']:
            intake = row['intake']
            title = row['title'].strip()
            slot = f"{playlist['name']} · Track {row['order']}"
            if intake['action']=='reuse':
                reused.append(f"{title} · {slot} · {Path(intake['path']).name}")
            elif intake['action']=='review':
                review.append(f"{title} · {slot} · {intake['reason']}")
            else:
                original_staging = row.get('unprocessed_staging',row['staged'])
                titles_by_staged_path.setdefault(original_staging,title)
    new_files = [f"{titles_by_staged_path.get(item['staged'],Path(item['staged']).stem)} · {Path(item['staged']).name}"
                 for item in plan['files']]
    ui.groups.clear()
    group('playlists','Playlists',playlists,expanded=True)
    if source_tracks:
        group('source','All source tracks',source_tracks)
    if reused:
        group('reuse','Already in GIG_Music',reused,green=True)
    if new_files:
        group('new','Files for Platinum Notes and Mixed In Key',new_files,expanded=True)
    if review:
        group('review','Tracks to review',review,expanded=True)


def choose_destination(collection, ui, message, button, current):
    saved = ET.parse(collection).getroot()
    paths = [list(path) for path, _ in batch.folder_nodes(saved)]
    dj.require(paths, 'No playlist folders were found in the saved Traktor collection.')
    preferred = [path for path in paths if path == current or (isinstance(current,str) and path[-1] == current)]
    answer = ui.ask(message, ['Cancel',button], folders=paths,
                    selection=preferred[0] if len(preferred)==1 else None)
    if answer.get('buttonReturned') != button:
        return None
    folder = answer.get('folderReturned')
    dj.require(folder in paths, 'Choose a Traktor playlist folder before continuing.')
    return folder


def start_selected(selected, state, ui):
    collection = starter.DEFAULT_COLLECTION
    ui.stage = 1
    if hasattr(ui,'groups'):
        ui.groups.clear()
    with ui.progress('Looking for playlist exports'):
        archives = zip_intake.discover(selected)
        exports = [] if archives else starter.find_exports(selected)
    if not (archives or exports) and isinstance(ui,Dialogs):
        ui.ask('This folder contains no Pioneer ZIPs or unpacked playlist exports.',['Done'])
        return
    if archives:
        contents = '1 ZIP file' if len(archives)==1 else f'{len(archives)} ZIP files'
    else:
        contents = '1 playlist export' if len(exports)==1 else f'{len(exports)} playlist exports'
    folder = choose_destination(collection,ui,f"Found {contents} in “{selected.name}”\n\n"
                                "Choose the destination from your saved Traktor playlist tree.",
                                'Stage tracks',starter.DEFAULT_FOLDER)
    if folder is None:
        return
    config = SimpleNamespace(source=str(selected),work=None,folder=folder,
                             library=str(dj.DEFAULT_LIBRARY),collection=str(collection),
                             exports=exports,archives=archives)
    with ui.progress('Scanning Pioneer exports and comparing tracks with GIG_Music.'):
        starter.start(config,state,progress=getattr(ui,'on_progress',None))
    after_intake(starter.active_job(state),ui)


def requires_processing_confirmation(job, plan, ui):
    if not plan['files']:
        return False
    if (job/'finder-pn-mik-confirmation.json').exists():
        return False
    zip_intake.remember_pn_backups(job)
    ui.stage = 2
    while True:
        r=ui.ask(f"Waiting for Platinum Notes and Mixed In Key\n\n"
                 f"Run Platinum Notes, then Mixed In Key, on the {len(plan['files'])} files in songs-list. "
                 "Return to this window and choose PN and MIK are done.",
                 ['Later','Open songs-list','PN and MIK are done'])
        choice = r.get('buttonReturned')
        if choice=='Open songs-list':
            ui.open(Path(plan['staging']))
        elif choice=='PN and MIK are done':
            dj.write(job/'finder-pn-mik-confirmation.json',{'confirmed_by_user':True})
            return False
        else:
            return True


def missing_comment_answer(prompt, ui):
    r=ui.ask(prompt.removesuffix(' [y/N]: '),['Keep on hold','Leave MIK blank'])
    return 'y' if r.get('buttonReturned')=='Leave MIK blank' else ''


def import_summary(job, ui, next_source=None, state=None):
    receipt=job/'traktor-import.json'
    verified=batch.verify_current_install(receipt)
    saved = dj.load(receipt)
    if hasattr(ui,'set_group'):
        restore_track_lists(dj.load(job/'batch.json'),ui)
        aliases = saved.get('reused_library_aliases',[])
        if aliases:
            ui.set_group('aliases','Linked to existing Traktor entries',
                         [f"{r['title']} · {r['playlist']}" for r in aliases],green=True)
    ui.stage = 6
    destination = saved['folder']
    folder = ' → '.join(destination) if isinstance(destination,list) else destination
    playlists = len(verified['playlists'])
    total = sum(verified['playlists'].values())
    buttons = completion_buttons(job, next_source)
    playlist_label = 'playlist' if playlists==1 else 'playlists'
    r=ui.ask(f"{playlists} {playlist_label} · {total} playlist entries · {folder}\n\n"
             'Recommended before your next set: open these playlists in Traktor and spot-check '
             'playback, cues, loops and beatgrids.',
             buttons,heading='Import complete',default='Done')
    if r.get('buttonReturned')=='Start next batch':
        start_selected(next_source,state,ui)
    elif r.get('buttonReturned')=='Review cleanup':
        review_cleanup(job,ui)


def completion_buttons(job, next_source):
    buttons = ['Done']
    if (job/'zip-inputs.json').is_file() and not (job/'cleanup-completed.json').is_file():
        buttons.append('Review cleanup')
    if next_source is not None:
        config = dj.load(job/'starter.json')
        files = zip_intake.discover(next_source)
        records = dj.load(job/'zip-inputs.json') if (job/'zip-inputs.json').is_file() else []
        known = {path:r['sha256'] for r in records for path in [r['original'],*r.get('copies',[])]}
        if not config.get('archives') or any(str(p) not in known or dj.sha(p)!=known[str(p)] for p in files):
            buttons.append('Start next batch')
    return buttons


def already_covered(job, ui, next_source=None, state=None):
    ui.stage = 6
    answer = ui.ask('These playlists are already covered by the Traktor collection.',
                    completion_buttons(job,next_source),heading='Already in Traktor',default='Done')
    if answer.get('buttonReturned')=='Review cleanup':
        review_cleanup(job,ui)
    elif answer.get('buttonReturned')=='Start next batch':
        start_selected(next_source,state,ui)


def review_cleanup(job, ui):
    config = dj.load(job/'starter.json')
    plan = dj.load(job/'batch.json')
    if not batch.app_closed():
        ui.ask('Quit Traktor before cleanup so the app can check the final saved references.', ['Done'],
               heading='Traktor is open')
        return
    with ui.progress('Checking which working files can be removed'):
        review = zip_intake.cleanup_plan(job,config,plan)
    if review['blocked']:
        ui.ask('\n'.join(review['blocked']),['Done'],heading='Keep these working files for now')
        return
    archives = '\n'.join(Path(row['original']).name for row in review['archives'])
    targets = '\n'.join(Path(path).name for path in review['targets'])
    pn_backups = review['pn_backups']
    sections = [
        dict(heading='Original ZIPs stay in the source folder', detail=archives, tone='ready'),
        dict(heading='Working folders to move to Trash', detail=targets, tone='attention'),
    ]
    if pn_backups:
        root = Path(dj.load(job/'pn-backup-baseline.json')['folder'])
        backup_names = '\n'.join(str(Path(row['path']).relative_to(root)) for row in pn_backups)
        sections.append(dict(heading=f'Platinum Notes backups to move to Trash · {len(pn_backups)}',
                             detail=backup_names,tone='attention'))
    result = ui.ask('Review the working files before moving them to Trash.',
                   ['Later','Move working files to Trash'],heading='Review cleanup',default='Later',sections=sections)
    if result.get('buttonReturned')!='Move working files to Trash':
        return
    dj.require(batch.app_closed(), 'Traktor opened after the cleanup review. Quit it and review again.')
    with ui.progress('Moving verified working folders to Trash'):
        completed = zip_intake.apply_cleanup(job,config,plan,review,ui.trash)
    zip_count = len(completed['originals'])
    zip_label = 'ZIP' if zip_count==1 else 'ZIPs'
    backup_count = len(completed.get('pn_backups_trashed',[]))
    answer = ui.ask(f"{zip_count} original {zip_label} left in the source folder.\n"
                    f"{len(completed['trashed'])} working folders and {backup_count} Platinum Notes backups moved to Trash.",
                    ['Done','Open source folder'],heading='Cleanup complete',default='Done')
    if answer.get('buttonReturned')=='Open source folder':
        ui.open(Path(config['input']))


def review_issues(report):
    grouped = {}
    for playlist in report.get('playlists', []):
        manifest_path = Path(playlist.get('job',''))/'manifest.json'
        rows = {r['track_id']:r for r in dj.load(manifest_path)['tracks']} if manifest_path.is_file() else {}
        for issue in playlist.get('problems',[]):
            row=rows.get(issue['track_id'],{})
            unchanged = issue.get('code')=='pn_unchanged' or issue.get('detail')==dj.PN_UNCHANGED_MESSAGE
            path=issue.get('path') or row.get('staged')
            key=(path if path else (playlist['name'],issue['track_id']),issue['reason'],issue.get('detail'))
            title=(row.get('title') or issue.get('title') or (Path(path).stem if path else 'Source track')).strip()
            item=grouped.setdefault(key,dict(title=title,unchanged=unchanged,
                                             reason=issue['reason'],slots=[],playlist_slots=[]))
            item['playlist_slots'].append(f"{playlist['name'].strip()} · Track {row.get('order',issue['track_id'])}")
            if row:
                item['slots'].append(dict(playlist=playlist['name'],track_id=row['track_id'],
                                          source_sha256=row['source_sha256']))
    return list(grouped.values())


def show_review(job, report, ui, *, resuming=False):
    ui.stage = 3
    issues=review_issues(report)
    playlists=report.get('playlists',[])
    ready=[p['name'] for p in playlists if p['status'] in {'ready_for_promotion','audio_prepared'}]
    held=[p['name'] for p in playlists if p.get('problems') or p['status'] in {'review_revision','pending_duplicate_decisions'}]
    sections=[]
    for issue in issues:
        if issue['unchanged']:
            detail="The audio matches the original. Platinum Notes may have left it unchanged. Rerun PN or keep the verified audio as-is."
            if len(issue['slots'])>1:
                detail+=f" This file is shared by {len(issue['slots'])} playlists."
        else:
            if issue['reason']=='Processed audio validation failed':
                detail='The importer could not verify the processed file. Retry the check. If it still fails, run Platinum Notes and Mixed In Key again on this track.'
            elif issue['reason']=='Processed audio mismatch/damage':
                detail='The processed file could not be matched to the original recording. Check you processed the correct file, then recheck.'
            else:
                detail=issue['reason']
        slots='\n'.join(issue['playlist_slots'])
        sections.append(dict(heading=issue['title'],detail=f'{slots}\n{detail}',tone='attention'))
    duplicate_hold = False
    match_decisions = {}
    unresolved = 0
    saved_path = job/'consolidation-decisions.json'
    saved = dj.load(saved_path) if saved_path.is_file() else {}
    for playlist in playlists:
        if playlist['status'] != 'pending_duplicate_decisions':
            continue
        duplicate_hold = True
        report_path = Path(playlist['job'])/'required-duplicate-decisions.json'
        rows = dj.load(report_path) if report_path.is_file() else []
        manifest = Path(playlist['job'])/'manifest.json'
        prepared = {row['track_id']: row.get('prepared_sha256')
                    for row in dj.load(manifest)['tracks']} if manifest.is_file() else {}
        if not rows:
            unresolved += 1
        for row in rows:
            candidates = [candidate for candidate in row['candidates'] if candidate['evidence'].get('supported')]
            matched = exact_library_match(candidates, prepared.get(row['track_id']))
            if matched:
                decision = dict(track_id=row['track_id'], action='reuse', metadata='preserve',
                                path=matched['path'], expected_sha256=matched['sha256'])
                if decision in saved.get(playlist['name'], []):
                    continue
                match_decisions.setdefault(playlist['name'], []).append(decision)
                reason = (f"GIG_Music already has {Path(matched['path']).name}. "
                          "The audio, cues and beatgrid match. Both playlists can use this file.")
            else:
                unresolved += 1
                reason = ("There is no single verified copy with matching cues and beatgrid. "
                          "Open the review folder to see the candidate files and comparisons.")
            detail = f"{playlist['name']} · Track {row['order']}\n{reason}"
            sections.append(dict(heading=row['title'].strip(),detail=detail,tone='attention'))
    if duplicate_hold and not (issues or match_decisions or unresolved):
        if resuming:
            return True
        ui.ask('Your track choice is saved. Preparation did not advance. Open the batch reports for details.',
               ['Done','Open batch reports'], heading='Preparation paused again')
        return False
    if ready:
        stage = 'Ready to import after review' if duplicate_hold else 'Audio checks passed'
        sections.append(dict(heading=stage,detail='\n'.join(ready),tone='ready'))
    if held:
        sections.append(dict(heading='Import paused for',detail='\n'.join(name.strip() for name in held),tone='attention'))
    allowed=bool(issues and all(x['unchanged'] and x['slots'] for x in issues))
    use_match = bool(match_decisions and not unresolved and not issues)
    if duplicate_hold:
        primary = 'Use existing GIG_Music track' if use_match else 'Open review folder'
        buttons = ['Later', primary]
    else:
        primary = 'Use audio as-is' if allowed else 'Recheck files'
        buttons = ['Later','Open batch folder','Recheck files']
        if allowed:buttons.append(primary)
    headline=(('One recording needs a decision' if allowed else 'One track could not be verified') if len(issues)==1 else
              f'{len(issues)} recordings need review' if issues else
              'Library match needs review' if duplicate_hold else 'Review before importing')
    message = 'No playlists from this batch have been imported into Traktor.'
    if use_match:
        message += ' Use the copy in GIG_Music to finish preparing the batch.'
    elif duplicate_hold:
        message += ' The library match needs a decision before the batch can continue.'
    else:
        message += ' See which track needs attention below.'
    choice=ui.ask(message,buttons,heading=headline,sections=sections,default=primary).get('buttonReturned')
    if choice=='Use existing GIG_Music track' and use_match:
        for name, decisions in match_decisions.items():
            selected = {row['track_id']: row for row in saved.get(name, [])}
            selected.update((row['track_id'], row) for row in decisions)
            saved[name] = list(selected.values())
        dj.write(saved_path, saved)
        return True
    if choice=='Open review folder' and duplicate_hold:
        ui.open(Path(next(p['job'] for p in playlists if p['status']=='pending_duplicate_decisions')))
    if choice=='Open batch folder':
        ui.open(job)
    if choice=='Use audio as-is' and allowed:
        path=job/'mik-approvals.json'
        existing=dj.load(path) if path.exists() else []
        approved={(r['playlist'],r['track_id'],r['action']) for r in existing}
        for issue in issues:
            for slot in issue['slots']:
                if (slot['playlist'],slot['track_id'],'allow_unchanged_audio') not in approved:
                    existing.append({**slot,'action':'allow_unchanged_audio',
                                     'reason':'User chose to keep this verified unchanged audio in the Finder dialog'})
        dj.write(path,existing)
        return True
    return choice=='Recheck files'


def exact_library_match(candidates, prepared_hash):
    if len(candidates) != 1:
        return None
    candidate, = candidates
    comparisons = candidate['cue_comparisons']
    if not prepared_hash or prepared_hash != candidate['sha256'] or len(comparisons) != 1:
        return None
    cues, = comparisons
    def grid_signature(grids):
        return [{key: float(value) if key in {'START','LEN'} else value
                 for key, value in grid.items()} for grid in grids]
    if (cues['incoming_only'] or cues['existing_only']
            or any(p['start_delta_ms'] or p['length_delta_ms'] or p['label_changed'] for p in cues['pairs'])
            or float(cues['incoming_bpm']) != float(cues['existing_bpm'])
            or grid_signature(cues['incoming_grids']) != grid_signature(cues['existing_grids'])):
        return None
    return candidate


def continue_selected(job, ui, *, review_already_done=False, auto_install=False):
    path=job/'batch.json'
    if not path.is_file() or dj.load(path)['status']=='staging_planned':
        r=ui.ask('Intake was interrupted. Resume the existing batch?', ['Later','Resume intake'])
        if r.get('buttonReturned')=='Resume intake':
            with ui.progress('Resuming playlist preparation'):
                starter.run_intake(job,dj.load(job/'starter.json'),progress=getattr(ui,'on_progress',None))
            after_intake(job,ui)
        return
    plan=dj.load(path)
    restore_track_lists(plan,ui)
    receipt=job/'traktor-import.json'
    installing = False
    if receipt.is_file():
        persisted=dj.load(receipt)
        if dj.sha(persisted['collection'])!=persisted['before_sha256'] or not persisted['created_playlists']:
            import_summary(job,ui)
            return
        ui.stage = 4
        r=ui.ask('The import was prepared. Quit Traktor and resume the saved import.', ['Later','Resume import'])
        if r.get('buttonReturned')!='Resume import':
            return
        installing = True
    elif (job/'nothing-to-import.json').is_file():
        after_intake(job,ui)
        return
    elif requires_processing_confirmation(job,plan,ui):
        return
    else:
        preparation=job/'preparation.json'
        ready=preparation.is_file() and all(p['status'] in starter.SKIP|{'audio_prepared'}
                                          for p in dj.load(preparation)['playlists'])
        if ready:
            ui.stage = 4
            prepared = dj.load(preparation)
            names = '\n'.join(f"{p['name']} · {p.get('tracks', p.get('original_slots', ''))} tracks"
                              for p in prepared['playlists'] if p['status']=='audio_prepared')
            if not auto_install or not batch.app_closed():
                r=ui.ask('Ready to install in Traktor\n\nThe playlists below are prepared. '
                         'Quit Traktor, then choose Import into Traktor.\n\n'+names,
                         ['Later','Import into Traktor'])
                if r.get('buttonReturned')!='Import into Traktor':
                    return
            installing = True
        elif (job/'validation.json').is_file() or not plan['files']:
            status_path = job/'validation.json'
            status = dj.load(status_path) if status_path.is_file() else plan
            if preparation.is_file() and not any(p.get('problems') for p in status['playlists']):
                status = dj.load(preparation)
            if not review_already_done and not show_review(job,status,ui,resuming=True):
                return
    # Batches started with the old text field still get an explicit folder choice.
    settings = job/'starter.json'
    if not receipt.is_file():
        config = dj.load(settings)
        if isinstance(config['folder'],str):
            folder = choose_destination(config['collection'],ui,'Confirm the destination for this batch.',
                                        'Use selected folder',config['folder'])
            if folder is None:
                return
            config['folder'] = folder
            dj.write(settings,config)
    ui.stage = 4 if installing else 3
    if installing and not batch.app_closed():
        r = ui.ask('Traktor is still open. Quit it to save the new playlists to the collection.',
                   ['Later','Check again'])
        if r.get('buttonReturned')=='Check again':
            continue_selected(job,ui)
        return
    message = ('Writing playlists to Traktor and verifying the saved collection.' if installing else
               'Checking processed audio and preparing your Traktor playlists.')
    with ui.progress(message):
        starter.resume(job,ask=lambda prompt:missing_comment_answer(prompt,ui),prepare_only=not installing,
                       progress=getattr(ui,'on_progress',None))
    if receipt.is_file():
        import_summary(job,ui)
        return
    preparation=job/'preparation.json'
    if preparation.is_file():
        report=dj.load(preparation)
        if all(p['status'] in starter.SKIP|{'audio_prepared'} for p in report['playlists']):
            if not installing:
                continue_selected(job,ui,auto_install=True)
            else:
                ui.ask('Traktor was not ready to save the playlists. The batch is prepared. '
                       'Quit Traktor and resume from Finder.',['Done'])
            return
    else:
        report=dj.load(job/'validation.json')
    if show_review(job,report,ui):
        continue_selected(job,ui,review_already_done=True)


def dispatch(selected, state, ui):
    selected=Path(selected).resolve()
    dj.require(selected.is_dir(), 'Select one export folder in Finder.')
    if isinstance(ui,Dialogs):
        ui.session_parent = selected
    state.mkdir(parents=True,exist_ok=True)
    with (state/'finder.lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            ui.ask('An import check is already running. Open this action again when it finishes.',['Done'])
            return
        job=starter.active_job(state)
        if job is not None:
            m=job/'batch.json'
            config = dj.load(job/'starter.json')
            if belongs(selected,config,dj.load(m) if m.is_file() else None):
                if isinstance(ui,Dialogs) and config.get('input'):
                    ui.session_parent = Path(config['input'])
                if starter.complete(job):
                    if (job/'traktor-import.json').is_file():
                        import_summary(job,ui,selected,state)
                    else:
                        already_covered(job,ui,selected,state)
                else:
                    continue_selected(job,ui)
                return
            if not starter.complete(job):
                text=report_text(dj.load(m)) if m.is_file() else 'Intake has not finished.'
                r=ui.ask(f"Another batch is active\n\n{text}\n\nFinish that batch before starting a different one.",
                         ['Later','Open active batch folder'])
                if r.get('buttonReturned')=='Open active batch folder':
                    ui.open(Path(dj.load(job/'starter.json')['work']))
                return
        start_selected(selected,state,ui)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',nargs='+')
    parser.add_argument('--state',type=Path,default=DEFAULT_STATE)
    args=parser.parse_args()
    ui=Dialogs()
    try:
        dj.require(len(args.folder)==1,'Select one export folder or one folder containing multiple exports.')
        args.state.mkdir(parents=True,exist_ok=True)
        with (args.state/'finder-run.log').open('a') as log, redirect_stdout(log):
            try:
                dispatch(args.folder[0],args.state,ui)
            except KeyboardInterrupt:
                print('Import paused. Open the same folder in Finder to resume.',flush=True)
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as error:
        with (args.state/'finder-run.log').open('a') as log:
            print(f'Import stopped at stage {ui.stage}: {error}', file=log)
        r=ui.ask(f"The import stopped\n\n{error}",['Done','Open batch reports'])
        if r.get('buttonReturned')=='Open batch reports':
            ui.open(starter.active_job(args.state) or args.state)
    finally:
        ui.close()


if __name__ == '__main__':
    main()
