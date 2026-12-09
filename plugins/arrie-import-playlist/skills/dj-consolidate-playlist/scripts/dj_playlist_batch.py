"""Batch staging, saved Traktor installation, and independent read-back."""
from __future__ import annotations

import argparse
import collections
import copy
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unicodedata
import uuid
import xml.etree.ElementTree as ET

import dj_workflow as dj


def canonical_name(name):
    return unicodedata.normalize('NFC', str(name)).casefold()


def primary_keys(node):
    return [x.get('KEY') for x in node.findall('./PLAYLIST/ENTRY/PRIMARYKEY')]


def location_key(entry):
    location = entry.find('LOCATION')
    return ''.join(location.get(k, '') for k in ('VOLUME', 'DIR', 'FILE'))


def is_subsequence(short, long):
    remaining = iter(long)
    return all(any(key == current for current in remaining) for key in short)


def playlist_status(name, rows, collection):
    named = [n for n in collection.findall('.//NODE[@TYPE="PLAYLIST"]') if n.get('NAME') == name]
    if not named:
        return 'new'
    keys = [dj.file_key(x['staged']) for x in rows if x['intake']['action'] == 'reuse']
    if len(named) != 1 or len(keys) != len(rows):
        return 'review_revision'
    saved = primary_keys(named[0])
    canonical = [canonical_name(k) for k in keys]
    existing = [canonical_name(k) for k in saved]
    if canonical == existing:
        return 'already_imported'
    return 'covered_by_existing' if is_subsequence(canonical, existing) else 'review_revision'


def batch_stage(sources, job, work, library, collection, decisions=None, *, progress=None):
    job, work = Path(job).resolve(), Path(work).resolve()
    path = job/'batch.json'
    stage = work/'songs-list'
    if path.exists():
        manifest = dj.load(path)
        dj.require(manifest['sources'] == [str(Path(s).resolve()) for s in sources]
                   and manifest['staging'] == str(stage), 'Existing batch has different inputs')
        if manifest['status'] == 'staging_planned':
            return finish_staging(path, manifest, progress=progress)
        return manifest
    dj.require(not stage.exists(), ('songs-list already exists', stage))
    saved = ET.parse(collection).getroot()
    rules = dj.load(decisions) if decisions else []
    registered = []
    seen_exports = set()
    if progress:
        progress(title=f'Found {len(sources)} playlist exports',message='Reading the playlist names and track lists.')
    for source in sources:
        root = dj.export_root(source)
        name, rows = dj.source_playlist(root)
        if progress:
            progress(title=f'Found {len(sources)} playlist exports',message=f'Reading {name}',
                     group=('playlists','Playlists',f'{name} · {len(rows)} tracks'))
            progress(title=f'Found {len(sources)} playlist exports',message=f'Reading {name}',
                     group=('source','All source tracks',[
                         f"{row['title'].strip()} · {name} · Track {row['order']}" for row in rows]))
        dj.read_source_analysis(rows, root)
        for row in rows:
            row['source_sha256'] = dj.sha(row['source'])
        identity = (name, tuple((r['track_id'], r['source_sha256']) for r in rows))
        if identity in seen_exports:
            registered.append((root, name, rows, None))
            continue
        seen_exports.add(identity)
        approved = [rule for rule in rules if rule['playlist'] == name]
        excluded = []
        for rule in approved:
            dj.require(rule['action'] == 'exclude' and rule.get('reason'), ('Unclear exclusion', rule))
            matched = [r for r in rows if r['track_id'] == rule['track_id']
                       and r['source_sha256'] == rule['source_sha256']]
            dj.require(len(matched) == 1, ('Exclusion does not identify one current source slot', rule))
            excluded.extend(matched)
        registered.append((root, name, rows, excluded))
    manifests, units, names = [], [], set()
    signals = {}
    job_names = set()
    audit_total = sum(len(rows)-len(excluded) for _,_,rows,excluded in registered if excluded is not None)
    checked = 0
    for root, name, rows, excluded in registered:
        if excluded is None:
            manifests.append(dict(name=name, source=str(root), status='duplicate_export', original_slots=len(rows)))
            continue
        slug = dj.playlist_nml_filename(name).removesuffix('.nml')
        child = job/slug
        duplicate_name = canonical_name(slug) in job_names
        if duplicate_name:
            child = job/f'{slug}-{dj.sha(root/"PIONEER/rekordbox/export.pdb")[:12]}'
        job_names.add(canonical_name(slug))
        keep = [r for r in rows if r not in excluded]
        dj.require(keep, ('Empty import after exclusions', name))
        def report_intake(number,row,decision):
            group = None
            if decision:
                key,label = {'reuse':('reuse','Already in GIG_Music'),
                             'process':('new','New tracks to stage'),
                             'review':('review','Tracks to review')}[decision['action']]
                detail = decision.get('path') if key=='reuse' else (
                    decision.get('reason') if key=='review' else None)
                item = f"{row['title'].strip()} · {name} · Track {row['order']}"
                if detail:
                    item += f" · {Path(detail).name if key=='reuse' else detail}"
                group = (key,label,item)
            progress(title='Checking GIG_Music',message=f"{name} · {row['title'].strip()}",
                     done=checked+number-(decision is None),total=audit_total,group=group)
        if progress:
            progress(title='Reading the GIG_Music inventory',message=name,done=checked,total=audit_total)
        audit = dj.intake_delta(keep, library, child, collection,
                                progress=report_intake if progress else None)
        checked += len(keep)
        for row, decision in zip(keep, audit['rows']):
            row['intake'] = decision
            row['staged'] = decision.get('path') if decision['action'] == 'reuse' else None
            if row['staged']:
                row['prepared_sha256'] = decision['sha256']
        status = 'review_revision' if duplicate_name else playlist_status(name, keep, saved)
        if status == 'new':
            for row in keep:
                if row['intake']['action'] != 'process':
                    continue
                candidate = next((x for x in units if x['sha256'] == row['source_sha256']), None)
                if candidate is None:
                    meta = dj.audio_info(row['source'])
                    labels = dj.intake_labels(row['title'], meta['title'], Path(row['source']).stem)
                    for other in units:
                        if abs(meta['duration'] - other['duration']) > (3 if labels & set(other['labels']) else .25):
                            continue
                        for file in (row['source'], other['source']):
                            if file not in signals:
                                signals[file] = dj.decode_mono(file, 4000)
                        evidence = dj.compare_intake_windows(signals[other['source']], signals[row['source']])
                        if evidence.get('supported') and not evidence.get('timing_review_required'):
                            candidate = other
                            row['shared_batch_evidence'] = evidence
                            break
                if candidate is None:
                    name_base = Path(dj.clean_name(row['original_filename'], row['title']))
                    filename, index = name_base.name, 2
                    while canonical_name(filename) in names:
                        filename = f'{name_base.stem} ({index}){name_base.suffix}'
                        index += 1
                    names.add(canonical_name(filename))
                    candidate = dict(source=row['source'], staged=str(stage/filename), sha256=row['source_sha256'],
                                     duration=meta['duration'], labels=sorted(labels))
                    units.append(candidate)
                row['staged'] = candidate['staged']
                row['staged_original_sha256'] = candidate['sha256']
            status = 'awaiting_intake_review' if audit['counts']['review'] else (
                'awaiting_manual_pn_mik' if audit['counts']['process'] else 'ready_for_duplicate_audit')
        manifest = dict(version=dj.VERSION, source_input=str(root), source_export=str(root),
                        working_directory=str(work), playlist_name=name, staging_folder=str(stage),
                        status=status, tracks=keep, excluded=excluded, intake_counts=audit['counts'])
        dj.write(child/'manifest.json', manifest)
        dj.write(child/'source-playlist.json', dict(name=name, count=len(rows), tracks=rows))
        manifests.append(dict(job=str(child), name=name, status=status, original_slots=len(rows)))
    manifest = dict(status='staging_planned', sources=[str(Path(s).resolve()) for s in sources],
                    staging=str(stage), playlists=manifests, files=units)
    dj.write(path, manifest)
    return finish_staging(path, manifest, progress=progress)


def finish_staging(path, manifest, *, progress=None):
    stage = Path(manifest['staging'])
    stage.mkdir(exist_ok=True)
    for number,item in enumerate(manifest['files'],1):
        target = Path(item['staged'])
        if progress:
            progress(title='Preparing songs-list',message=f'Copying {target.name}',
                     done=number-1,total=len(manifest['files']))
        if not target.exists():
            dj.copy_exclusive(item['source'], target, item['sha256'])
        dj.require(dj.sha(target) == item['sha256'], ('Staged bytes differ from plan', target))
    manifest['status'] = 'intake_verified'
    dj.write(path, manifest)
    return manifest


def batch_validate(job, approvals=None, *, progress=None):
    batch = dj.load(Path(job)/'batch.json')
    rules = dj.load(approvals) if approvals else []
    results = []
    for playlist in batch['playlists']:
        if playlist['status'] in {'already_imported', 'covered_by_existing', 'duplicate_export', 'review_revision'}:
            results.append(playlist)
            continue
        child = Path(playlist['job'])
        manifest = dj.load(child/'manifest.json')
        if (child/'apply-completed.json').exists():
            results.append({**playlist, 'status': 'audio_prepared'})
            continue
        if (child/'audit.json').exists():
            results.append({**playlist, 'status': manifest['status']})
            continue
        approved = [r for r in rules if r['playlist'] == playlist['name']]
        for rule in approved:
            rows = [t for t in manifest['tracks'] if t['track_id'] == rule['track_id']
                    and t['source_sha256'] == rule['source_sha256']]
            dj.require(len(rows) == 1 and rule['action'] in {'allow_missing_mik','allow_unchanged_audio'} and rule.get('reason'),
                       ('Stale or unsupported MIK exception', rule))
        def report_validation(number,row):
            progress(title='Verifying Platinum Notes and Mixed In Key',
                     message=f"{playlist['name']} · {row['title'].strip()}",
                     done=number-1,total=len(manifest['tracks']))
        plan = dj.finish_plan(child, allow_missing_mik=[r['track_id'] for r in approved if r['action']=='allow_missing_mik'],
                              allow_unchanged_audio=[r['track_id'] for r in approved if r['action']=='allow_unchanged_audio'],
                              progress=report_validation if progress else None)
        results.append({**playlist, 'status': plan['status'], 'problems': plan['problems']})
        if plan['problems']:
            continue
        validated = {r['track_id']: r for r in plan['rows']}
        for row in manifest['tracks']:
            result = validated[row['track_id']]
            row.setdefault('final_basename', Path(result['final']).name)
            row['prepared_sha256'] = result['processed_sha256']
            row['missing_mik_approved'] = result.get('missing_mik_approved', False)
            row['unchanged_audio_approved'] = result.get('unchanged_audio_approved', False)
            row.setdefault('unprocessed_staging', result['final'])
            row['staged'] = result['processed']
        manifest['status'] = 'ready_for_duplicate_audit'
        dj.write(child/'manifest.json', manifest)
    report = {'playlists': results}
    dj.write(Path(job)/'validation.json', report)
    return report


def prepare_batch(job, library, collection, decisions=None, index=None, *, progress=None):
    """Build, re-audit and copy approved playlist audio. No saved collection writes."""
    job = Path(job)
    batch = dj.load(job/'batch.json')
    working = ET.parse(collection).getroot()
    registered = working.find('COLLECTION')
    known = {location_key(e) for e in registered if e.find('LOCATION') is not None}
    approved = dj.load(decisions) if decisions else {}
    results = []
    for playlist in batch['playlists']:
        if playlist['status'] in {'already_imported', 'covered_by_existing', 'duplicate_export', 'review_revision'}:
            results.append(playlist)
            continue
        child = Path(playlist['job'])
        m = dj.load(child/'manifest.json')
        def report_track(number,row):
            progress(title='Checking tracks before import',
                     message=f"{playlist['name']} · {row['title'].strip()}",
                     done=number-1,total=len(m['tracks']))
        if progress:
            progress(title='Preparing the playlist',message=playlist['name'])
        if not (child/'apply-completed.json').exists():
            if m['status'] not in {'ready_for_duplicate_audit', 'awaiting_user_conflict_decisions'}:
                results.append({**playlist, 'status': 'pending_validation'})
                break
            audit_snapshot = child/'batch-audit-collection.nml'
            if not (child/'audit.json').exists():
                ET.ElementTree(working).write(audit_snapshot, encoding='utf-8')
                dj.audit_library(child, library, audit_snapshot, index,progress=report_track if progress else None)
            audit = dj.load(child/'audit.json')
            official = {row['track_id']:row for row in approved.get(playlist['name'], [])}
            actionable = []
            blocked = []
            rechecked = False
            for track, row in zip(m['tracks'], audit['rows']):
                dj.require(track['track_id']==row['track_id'], 'Audit slot differs from manifest')
                matches = [x for x in row['candidates'] if x['evidence'].get('supported')]
                choice = official.get(row['track_id'])
                if choice:
                    actionable.append(choice)
                elif track.get('intake',{}).get('action')=='reuse':
                    selected = next((c for c in matches if canonical_name(c['path'])==canonical_name(track['intake']['path'])), None)
                    if selected is None:
                        blocked.append(row)
                    else:
                        metadata = 'preserve' if selected['cue_comparisons'] else 'source'
                        actionable.append(dict(track_id=row['track_id'], action='reuse', metadata=metadata, path=selected['path']))
                elif len(matches)==1 and matches[0].get('verified_filename_collision'):
                    candidate = matches[0]
                    actionable.append(dict(track_id=row['track_id'],action='reuse',metadata='preserve',
                                           path=candidate['path'],expected_sha256=candidate['sha256']))
                elif not matches:
                    name = track.get('final_basename') or Path(track['staged']).name
                    target = Path(library)/name
                    if target.is_file():
                        candidate = dj.recheck_library_collision(track,target,audit['collection'])
                        if candidate:
                            row['candidates'] = [c for c in row['candidates'] if c['path']!=candidate['path']]
                            row['candidates'].append(candidate)
                            rechecked = True
                            actionable.append(dict(track_id=row['track_id'],action='reuse',metadata='preserve',
                                                   path=candidate['path'],expected_sha256=candidate['sha256']))
                            continue
                        raise ValueError(f"“{row['title'].strip()}” would overwrite {target.name} in GIG_Music. "
                                         "The importer could not verify that it is the same recording.")
                    actionable.append(dict(track_id=row['track_id'], action='add', metadata='source'))
                else:
                    blocked.append(row)
            if rechecked:
                dj.write(child/'audit.json',audit)
            if blocked:
                decisions_path=child/'required-duplicate-decisions.json'
                dj.write(decisions_path, blocked)
                results.append({**playlist,'status':'pending_duplicate_decisions','details':str(decisions_path)})
                break
            decision_path=child/'batch-consolidation-decisions.json'
            if not (child/'apply-journal.json').exists():
                dj.write(decision_path, actionable)
                dj.prepare_final(child, decision_path)
            def report_copy(number,row):
                progress(title='Adding verified audio to GIG_Music',
                         message=f"{playlist['name']} · {row['title'].strip()}",
                         done=number-1,total=sum(r['action']=='add' for r in actionable))
            dj.apply_plan(child,progress=report_copy if progress else None)
        verified = dj.verify_final(child)
        m = dj.load(child/'manifest.json')
        nml = child/m['playlist_nml']
        for e in ET.parse(nml).findall('./COLLECTION/ENTRY'):
            key=location_key(e)
            if key not in known:
                registered.append(e)
                known.add(key)
        registered.set('ENTRIES',str(len(registered)))
        results.append({**playlist, 'status':'audio_prepared', 'tracks':verified['tracks'], 'nml':str(nml)})
    report={'playlists':results}
    dj.write(job/'preparation.json',report)
    return report


def nmls_for_batch(job):
    batch = dj.load(Path(job)/'batch.json')
    files = []
    for playlist in batch['playlists']:
        if playlist['status'] in {'already_imported', 'covered_by_existing', 'duplicate_export'}:
            continue
        child = Path(playlist['job'])
        m = dj.load(child/'manifest.json')
        dj.require((child/'apply-completed.json').is_file(), ('Audio has not passed final verification', playlist['name']))
        dj.verify_final(child)
        files.append(child/m['playlist_nml'])
    dj.require(files, 'No ready playlists to install')
    return files


def app_closed():
    return subprocess.run(['pgrep', '-f', r'/MacOS/Traktor( Pro [0-9]+)?$'],
                          capture_output=True).returncode == 1


def replace_collection(path, expected_hash, data, is_closed):
    dj.require(is_closed() and dj.sha(path) == expected_hash, 'Traktor is open or the saved collection changed')
    fd, scratch = tempfile.mkstemp(prefix='.dj-playlists-', dir=path.parent)
    try:
        os.fchmod(fd, path.stat().st_mode & 0o777)
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        dj.require(is_closed() and dj.sha(path) == expected_hash, 'Traktor is open or the saved collection changed')
        os.replace(scratch, path)
    finally:
        Path(scratch).unlink(missing_ok=True)


def folder_nodes(root):
    """Yield folder paths in saved tree order, omitting Traktor's synthetic root."""
    def walk(node, path):
        if node.get('TYPE') != 'FOLDER':
            return
        name = node.get('NAME')
        if not name:
            return
        if name != '$ROOT':
            path = (*path, name)
            yield path, node
        for child in node.findall('./SUBNODES/NODE'):
            yield from walk(child, path)
    for node in root.findall('./PLAYLISTS/NODE'):
        yield from walk(node, ())


def folder_for(root, folder):
    if isinstance(folder, (list, tuple)):
        matches = [node for path, node in folder_nodes(root) if path == tuple(folder)]
    else:
        # Accept old receipts and the terminal command's unique short names.
        matches = [node for path, node in folder_nodes(root) if path[-1] == folder]
    dj.require(len(matches) == 1, ('Traktor folder missing or ambiguous', folder))
    sub = matches[0].find('SUBNODES')
    if sub is None:
        sub = ET.SubElement(matches[0], 'SUBNODES', COUNT='0')
    return sub


def verify_saved(collection, folder, playlists, metadata, portable_library=None):
    root = ET.parse(collection).getroot()
    sub = folder_for(root, folder)
    entries = {location_key(e): e for e in root.findall('./COLLECTION/ENTRY') if e.find('LOCATION') is not None}
    result = {}
    for name, keys in playlists.items():
        nodes = [n for n in sub if n.get('NAME') == name]
        dj.require(len(nodes) == 1 and primary_keys(nodes[0]) == keys, ('Saved playlist membership/order differs', name))
        for key in keys:
            dj.require(key in entries, ('Missing collection entry', key))
            path = Path(dj.entry_path(entries[key]))
            dj.require(path.is_file(), ('Broken path', path))
            if portable_library:
                dj.require(path.resolve().is_relative_to(Path(portable_library).resolve())
                           or any(parent.samefile(portable_library) for parent in path.parents if parent.exists()),
                           ('Track is outside the portable library', path))
            if key in metadata:
                dj.require(dj.entry_signature(entries[key]) == dj.entry_signature(ET.fromstring(metadata[key])),
                           ('Saved cue, loop, grid, or track metadata differs', path))
        result[name] = len(keys)
    return result


def install(nmls, collection, folder, receipt, *, is_closed=app_closed, progress=None):
    collection, receipt = Path(collection), Path(receipt)
    if receipt.exists():
        state = dj.load(receipt)
        dj.require(state['collection'] == str(collection.resolve()) and state['folder'] == folder
                   and state['inputs'] == {str(Path(p).resolve()): dj.sha(p) for p in nmls}, 'Receipt belongs to another import')
        if not state.get('created_playlists'):
            return verify_install(receipt)
        if dj.sha(collection) != state['before_sha256']:
            return verify_install(receipt)
        staged = receipt.with_suffix('.planned.nml')
        dj.require(dj.sha(staged) == state['after_sha256'], 'Prepared collection changed')
        replace_collection(collection, state['before_sha256'], staged.read_bytes(), is_closed)
        return verify_install(receipt)
    dj.require(is_closed(), 'Close Traktor before installing')
    raw = collection.read_bytes()
    original = ET.fromstring(raw)
    patched = copy.deepcopy(original)
    sub = folder_for(patched, folder)
    col = patched.find('COLLECTION')
    existing = {location_key(e): e for e in col if e.find('LOCATION') is not None}
    saved_by_path = collections.defaultdict(list)
    for key, entry in existing.items():
        saved_by_path[canonical_name(dj.entry_path(entry))].append(key)
    state = dict(collection=str(collection.resolve()), folder=folder, playlists={}, metadata={},
                 created_playlists={}, created_entries=[], manual_check='pending',
                 inputs={str(Path(p).resolve()): dj.sha(p) for p in nmls}, reused_library_aliases=[])
    import hashlib
    state['before_sha256'] = hashlib.sha256(raw).hexdigest()
    for path in nmls:
        source = ET.parse(path).getroot()
        node, = source.findall('.//NODE[@TYPE="PLAYLIST"]')
        name = node.get('NAME')
        imported = {location_key(e): e for e in source.findall('./COLLECTION/ENTRY')}
        for ref in node.findall('./PLAYLIST/ENTRY/PRIMARYKEY'):
            key = ref.get('KEY')
            dj.require(key in imported, ('NML entry missing', key))
            if key in existing:
                continue
            incoming_path = Path(dj.entry_path(imported[key]))
            aliases = saved_by_path[canonical_name(incoming_path)]
            if not aliases:
                continue
            dj.require(len(aliases) == 1, ('Multiple Traktor entries match this path', key))
            saved_key, = aliases
            saved_entry = existing[saved_key]
            saved_path = Path(dj.entry_path(saved_entry))
            dj.require(incoming_path.is_file() and saved_path.is_file() and incoming_path.samefile(saved_path),
                       ('A similarly named Traktor track points to a different file', key))
            dj.require(saved_key not in imported, ('Playlist already contains another reference to this audio', key))
            ref.set('KEY', saved_key)
            imported[saved_key] = saved_entry
            state['reused_library_aliases'].append(dict(playlist=name,title=saved_entry.get('TITLE'),
                                                       source_key=key,saved_key=saved_key))
        keys = primary_keys(node)
        dj.require(keys and name not in state['playlists'], ('Empty or repeated playlist', name))
        state['playlists'][name] = keys
        same = [n for n in sub if n.get('NAME') == name]
        if same:
            dj.require(len(same) == 1 and primary_keys(same[0]) == keys, ('Existing playlist differs; review revision', name))
            continue
        for position,key in enumerate(keys,1):
            dj.require(key in imported, ('NML entry missing', key))
            entry = imported[key]
            if progress:
                progress(title='Linking tracks in Traktor',message=f"{name} · {entry.get('TITLE','')}",
                         done=position-1,total=len(keys))
            dj.require(Path(dj.entry_path(entry)).is_file(), ('Missing final audio', dj.entry_path(entry)))
            if key in existing:
                dj.require(dj.entry_signature(existing[key]) == dj.entry_signature(entry), ('Existing cues or metadata differ; re-audit', key))
            else:
                dj.require(not saved_by_path[canonical_name(dj.entry_path(entry))],
                           ('Another Traktor entry already uses this file', key))
                col.append(entry)
                existing[key] = entry
                saved_by_path[canonical_name(dj.entry_path(entry))].append(key)
                state['created_entries'].append(key)
            state['metadata'][key] = ET.tostring(entry, encoding='unicode')
        uuid_value = uuid.uuid4().hex
        node.find('PLAYLIST').set('UUID', uuid_value)
        state['created_playlists'][name] = uuid_value
        sub.append(node)
    if state['created_playlists']:
        col.set('ENTRIES', str(len(col)))
        sub.set('COUNT', str(len(sub)))
        for tag in ('COLLECTION', 'PLAYLISTS'):
            pattern = rb'<' + tag.encode() + rb'(?:\s[^>]*)?>.*?</' + tag.encode() + rb'>'
            matches = list(re.finditer(pattern, raw, re.S))
            dj.require(len(matches) == 1, ('Unexpected saved collection layout', tag))
            replacement = patched.find(tag)
            replacement.tail = None
            match = matches[0]
            raw = raw[:match.start()] + ET.tostring(replacement, encoding='utf-8') + raw[match.end():]
        candidate = receipt.with_suffix('.planned.nml')
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_bytes(raw)
        if progress:
            progress(title='Verifying the Traktor collection',
                     message='Checking playlist order, file paths, cues, loops and grids.')
        verify_saved(candidate, folder, state['playlists'], state['metadata'])
        backup = receipt.with_suffix('.before.nml')
        if not backup.exists():
            dj.copy_exclusive(collection, backup, state['before_sha256'])
        dj.require(dj.sha(backup) == state['before_sha256'], 'Existing backup differs from current preflight')
        state['backup'] = str(backup)
        state['after_sha256'] = dj.sha(candidate)
        dj.write(receipt, state)
        replace_collection(collection, state['before_sha256'], raw, is_closed)
    else:
        dj.write(receipt, state)
    return verify_install(receipt)


def verify_install(receipt, portable_library=None):
    state = dj.load(receipt)
    result = verify_saved(state['collection'], state['folder'], state['playlists'], state['metadata'], portable_library)
    return dict(status='saved_collection_verified', playlists=result,
                created=list(state['created_playlists']), manual_check=state['manual_check'])


def verify_current_install(receipt, portable_library=None):
    """Verify the live links after Traktor has been free to analyze and retag tracks."""
    state = dj.load(receipt)
    result = verify_saved(state['collection'],state['folder'],state['playlists'],{},portable_library)
    return dict(status='saved_collection_verified',playlists=result,
                created=list(state['created_playlists']), manual_check=state['manual_check'])


def rollback(receipt, *, is_closed=app_closed):
    state = dj.load(receipt)
    path = Path(state['collection'])
    dj.require(state.get('backup') and dj.sha(state['backup']) == state['before_sha256'], 'Verified rollback backup unavailable')
    dj.require(dj.sha(path) == state['after_sha256'], 'Collection changed after import; restoring this backup would discard later work')
    replace_collection(path, state['after_sha256'], Path(state['backup']).read_bytes(), is_closed)
    dj.require(dj.sha(path) == state['before_sha256'], 'Rollback read-back failed')
    return dict(status='rolled_back', audio='Audio retained. Review file-import journals before removing any copies.')


def cleanup_check(collection, folder, library=None, pioneer_archive=None):
    folder = Path(folder).resolve()
    root = ET.parse(collection)
    items = []
    for e in root.findall('./COLLECTION/ENTRY'):
        if e.find('LOCATION') is not None:
            items.append(Path(dj.entry_path(e)).resolve())
    for k in root.findall('./PLAYLISTS//PRIMARYKEY'):
        items.append(Path('/Volumes/'+k.get('KEY','').replace('/:','/')).resolve())
    references = sorted({str(p) for p in items if p.is_relative_to(folder)})
    local_audio = sorted(str(p) for p in folder.rglob('*') if p.is_file() and p.suffix.casefold() in dj.AUDIO)
    pioneer = sorted(str(p) for p in folder.rglob('export.pdb'))
    covered = {}
    if library:
        sizes = collections.defaultdict(list)
        wanted = {Path(p).stat().st_size for p in local_audio}
        for file in Path(library).rglob('*'):
            if file.is_file() and file.suffix.casefold() in dj.AUDIO and file.stat().st_size in wanted:
                sizes[file.stat().st_size].append(file)
        hashes = {}
        for p in local_audio:
            path = Path(p)
            source_hash = dj.sha(path)
            for candidate in sizes[path.stat().st_size]:
                if candidate not in hashes:
                    hashes[candidate] = dj.sha(candidate)
                if hashes[candidate] == source_hash:
                    covered[p] = str(candidate)
                    break
    preserved = []
    if pioneer_archive:
        archive = Path(pioneer_archive).resolve()
        dj.require(not archive.is_relative_to(folder), 'Pioneer archive must be outside cleanup folder')
        for database in pioneer:
            source = Path(database).parents[1]
            for file in source.rglob('*'):
                if not file.is_file():
                    continue
                dj.require(not file.is_symlink(), ('Unexpected Pioneer symlink', file))
                target = archive/file.relative_to(folder)
                target.parent.mkdir(parents=True, exist_ok=True)
                digest = dj.sha(file)
                if not target.exists():
                    dj.copy_exclusive(file, target, digest)
                dj.require(dj.sha(target) == digest, ('Pioneer archive differs', target))
            preserved.append(str(archive/Path(database).relative_to(folder)))
    unresolved = sorted(set(local_audio)-set(covered))
    status = 'references_present' if references else 'needs_cleanup_review' if unresolved or len(preserved)!=len(pioneer) else 'safe_for_saved_traktor'
    return dict(status=status,references=references,exact_audio_copies=covered,
                audio_to_reconcile_before_deletion=unresolved,pioneer_databases=pioneer,
                preserved_pioneer_databases=preserved)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest='command', required=True)
    stage = s.add_parser('stage')
    input_group=stage.add_mutually_exclusive_group(required=True)
    input_group.add_argument('--source', action='append')
    input_group.add_argument('--directory')
    for arg in ('job','work','library','collection'):
        stage.add_argument('--'+arg, required=True)
    stage.add_argument('--decisions')
    validate = s.add_parser('validate');validate.add_argument('--job', required=True);validate.add_argument('--approvals')
    prepare = s.add_parser('prepare')
    for arg in ('job','library','collection'):
        prepare.add_argument('--'+arg, required=True)
    prepare.add_argument('--decisions');prepare.add_argument('--index')
    install_cmd = s.add_parser('install')
    source = install_cmd.add_mutually_exclusive_group(required=True)
    source.add_argument('--nml', action='append')
    source.add_argument('--batch-job')
    for arg in ('collection','folder','receipt'):
        install_cmd.add_argument('--'+arg, required=True)
    for cmd in ('verify','confirm-smoke-test','rollback'):
        q = s.add_parser(cmd); q.add_argument('--receipt', required=True)
        if cmd == 'verify':q.add_argument('--portable-library')
        if cmd == 'confirm-smoke-test':
            q.add_argument('--notes', required=True)
    clean = s.add_parser('cleanup-check');clean.add_argument('--collection', required=True);clean.add_argument('--folder', required=True);clean.add_argument('--library');clean.add_argument('--archive-pioneer')
    a = p.parse_args()
    if a.command == 'stage':
        sources = a.source or sorted({str(p.parents[2]) for p in Path(a.directory).rglob('export.pdb')
                                      if p.parent.name.casefold() == 'rekordbox'
                                      and p.parent.parent.name.casefold() == 'pioneer'})
        dj.require(sources, 'No unpacked Pioneer exports found')
        result = batch_stage(sources,a.job,a.work,a.library,a.collection,a.decisions)
        result = {**result,'files':len(result['files'])}
    elif a.command == 'validate':result = batch_validate(a.job,a.approvals)
    elif a.command == 'prepare':result = prepare_batch(a.job,a.library,a.collection,a.decisions,a.index)
    elif a.command == 'install':result = install(a.nml or nmls_for_batch(a.batch_job),a.collection,a.folder,a.receipt)
    elif a.command == 'verify':result = verify_install(a.receipt,a.portable_library)
    elif a.command == 'rollback':result = rollback(a.receipt)
    elif a.command == 'cleanup-check':result = cleanup_check(a.collection,a.folder,a.library,a.archive_pioneer)
    else:
        verify_install(a.receipt)
        state = dj.load(a.receipt)
        dj.require(a.notes.strip(), 'Record the manual checks you performed')
        state['manual_check'] = dict(status='confirmed_by_user',notes=a.notes)
        dj.write(a.receipt,state)
        result = verify_install(a.receipt)
    import json
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
