"""Own the ZIP inputs and review the disposable files for a Traktor intake."""
from __future__ import annotations

from pathlib import Path, PurePosixPath
import tempfile
import unicodedata
import zipfile

import dj_playlist_batch as batch
import dj_workflow as dj

PN_BACKUP_FOLDER = dj.configured_path('pn_backup_folder','/Volumes/DJ Music/Platinum Notes Backups')


def backup_audio_files(root):
    for path in sorted(root.rglob('*')):
        if path.suffix.casefold() in dj.AUDIO and not path.is_symlink() and path.is_file():
            if path.resolve().is_relative_to(root):
                yield path


def remember_pn_backups(job, root=None):
    """Remember existing backup files before the user runs Platinum Notes."""
    root = Path(root) if root is not None else PN_BACKUP_FOLDER
    baseline = job/'pn-backup-baseline.json'
    if baseline.exists() or not root.is_dir() or root.is_symlink():
        return
    try:
        paths = [batch.canonical_name(path.relative_to(root)) for path in backup_audio_files(root)]
        dj.write(baseline,dict(folder=str(root),paths=paths))
    except OSError as error:
        print(f'Could not inventory the Platinum Notes backup folder: {error}',flush=True)


def verified_pn_backups(job, plan):
    baseline = job/'pn-backup-baseline.json'
    if not baseline.is_file():
        return []
    state = dj.load(baseline)
    root = Path(state['folder'])
    if not root.is_dir() or root.is_symlink():
        return []
    previous = set(state['paths'])
    staged = {batch.canonical_name(Path(row['staged']).name):row['sha256'] for row in plan['files']}
    result = []
    for path in backup_audio_files(root):
        expected = staged.get(batch.canonical_name(path.name))
        if expected and batch.canonical_name(path.relative_to(root)) not in previous:
            try:
                if dj.sha(path)==expected:
                    result.append(dict(path=str(path),sha256=expected))
            except OSError:
                continue
    return result


def discover(folder):
    return sorted(p for p in Path(folder).iterdir()
                  if p.suffix.casefold() == '.zip' and p.is_file() and not p.is_symlink())


def member_key(path):
    return unicodedata.normalize('NFC',str(path))


def inventory(directory):
    files = {}
    for path in sorted(directory.rglob('*')):
        dj.require(not path.is_symlink(), f'Symbolic link needs review: {path}')
        if path.is_file():
            name = member_key(path.relative_to(directory))
            dj.require(name not in files, f'Conflicting Unicode filenames: {path}')
            files[name] = dj.sha(path)
    return files


def original_folder(archive):
    with zipfile.ZipFile(archive) as handle:
        members = [PurePosixPath(entry.filename) for entry in handle.infolist() if not entry.is_dir()]
    content = [p.parts for p in members if p.parts and p.parts[0]!='__MACOSX' and p.name!='.DS_Store']
    roots = {parts[0] for parts in content}
    if len(roots)==1 and all(len(parts)>1 for parts in content):
        return next(iter(roots)), True
    return archive.stem, False


def extracted_folder(work, record):
    container = work if record.get('layout')=='direct' else work/'zip-extract'
    return container/record['directory']


def same_extracted_files(target, expected):
    if target.is_symlink() or not target.is_dir():
        return False
    def relevant(files):
        return {member_key(path):digest for path,digest in files.items() if Path(path).name!='.DS_Store'}
    return relevant(inventory(target))==relevant(expected)


def prepare(job, archives, find_exports, progress=None, *, work=None):
    """Keep ZIP folder names beside the original archives and journal their contents."""
    journal = job/'zip-inputs.json'
    if journal.is_file():
        records = dj.load(journal)
    else:
        records = []
        seen = {}
        names = set()
        for path in map(Path, archives):
            dj.require(path.is_file() and not path.is_symlink(), f'ZIP unavailable: {path}')
            dj.require(zipfile.is_zipfile(path), f'ZIP is incomplete or unreadable: {path.name}')
            digest = dj.sha(path)
            if digest in seen:
                seen[digest]['copies'].append(str(path))
                continue
            name, wrapped = original_folder(path)
            dj.require(name==Path(name).name and name not in {'','.','..'}
                       and batch.canonical_name(name)!='songs-list',
                       f'ZIP does not have a usable extraction folder name: {path.name}')
            canonical = batch.canonical_name(name)
            dj.require(canonical not in names,
                       f'Multiple ZIPs extract to “{name}”. Import them from separate folders.')
            names.add(canonical)
            record = dict(original=str(path), copies=[], sha256=digest,
                          directory=name, layout='direct', wrapped=wrapped)
            records.append(record)
            seen[digest] = record
        dj.write(journal,records)

    sources = []
    work = Path(work or job)
    for number, record in enumerate(records, 1):
        original = Path(record['original'])
        target = extracted_folder(work,record)
        target.parent.mkdir(parents=True,exist_ok=True)
        if progress:
            progress(title='Reading source ZIPs', message=f'Archive {number} of {len(records)} · {original.name}')
        if target.exists() and 'members' in record:
            dj.require(same_extracted_files(target,record['members']),
                       f'Extracted files changed. Review {original.name} before resuming.')
        else:
            dj.require(original.is_file() and dj.sha(original)==record['sha256'],
                       f'The original ZIP changed or is missing: {original.name}')
            with tempfile.TemporaryDirectory(prefix='.arrie-unpack-',dir=work) as scratch:
                unpacked = Path(scratch)/'payload'
                dj.safe_extract(original,unpacked)
                content = unpacked/record['directory'] if record.get('wrapped') else unpacked
                roots = find_exports(content)
                dj.require(roots, f'{original.name} contains no Pioneer playlist export.')
                record['exports'] = [str(Path(path).relative_to(content)) for path in roots]
                record['members'] = inventory(content)
                dj.require(dj.sha(original)==record['sha256'], f'ZIP changed while extracting: {original.name}')
                if target.exists() or target.is_symlink():
                    dj.require(same_extracted_files(target,record['members']),
                               f'“{target.name}” already exists and differs from the ZIP. The existing folder was left in place.')
                    record['preexisting'] = True
                dj.write(journal,records)
                if not record.get('preexisting'):
                    content.rename(target)
        sources.extend(str(target/root) for root in record['exports'])
    return sources


def approve_staged_discard(job, filename):
    """Record explicit approval to remove one staged version after a verified reuse."""
    config = dj.load(job/'starter.json')
    plan = dj.load(job/'batch.json')
    staged = Path(plan['staging'])
    dj.require(filename==Path(filename).name, 'Choose one filename in songs-list.')
    path = staged/filename
    receipt = job/'traktor-import.json'
    batch.verify_current_install(receipt,config['library'])
    matching = []
    for playlist in plan['playlists']:
        child = Path(playlist.get('job',''))
        report = child/'consolidation-plan.json'
        if report.is_file():
            matching.extend(row for row in dj.load(report)
                            if row['action']=='reuse' and member_key(row['source'])==member_key(path))
    destinations = {Path(row['final']).resolve() for row in matching}
    dj.require(len(destinations)==1 and path.is_file() and not path.is_symlink(),
               'The staged file must have one verified library copy before discarding it.')
    final, = destinations
    installed = dj.load(receipt)['playlists']
    dj.require(any(dj.file_key(final) in keys for keys in installed.values()),
               'The approved library copy is not linked in this import.')
    approval = dict(staged_sha256=dj.sha(path),final=str(final),final_sha256=dj.sha(final))
    dj.require(any(row.get('final_sha256')==approval['final_sha256'] and
                   row.get('source_sha256')==approval['staged_sha256'] for row in matching),
               'The staged or retained file changed after duplicate review.')
    decisions = job/'cleanup-discard-approvals.json'
    approved = dj.load(decisions) if decisions.is_file() else {}
    approved[member_key(path)] = approval
    dj.write(decisions,approved)
    return approval


def cleanup_plan(job, config, plan):
    """Read back the current collection and prove recoverability of the owned work."""
    records = dj.load(job/'zip-inputs.json')
    collection = Path(config['collection'])
    before_collection = dj.sha(collection)
    receipt = job/'traktor-import.json'
    if receipt.is_file():
        batch.verify_current_install(receipt, config['library'])
    else:
        dj.require((job/'nothing-to-import.json').is_file(),
                   'Finish the import before reviewing cleanup.')
        import xml.etree.ElementTree as ET
        saved = ET.parse(collection).getroot()
        for playlist in plan['playlists']:
            if playlist['status']=='duplicate_export':
                continue
            manifest = dj.load(Path(playlist['job'])/'manifest.json')
            dj.require(batch.playlist_status(playlist['name'],manifest['tracks'],saved)
                       in {'already_imported','covered_by_existing'},
                       f"Traktor no longer contains {playlist['name']} in the expected order.")
            library = Path(config['library']).resolve()
            for row in manifest['tracks']:
                audio = Path(row['staged']).resolve()
                dj.require(audio.is_file() and audio.is_relative_to(library),
                           f"A reused track has no verified library path: {row['title']}")

    archives, targets, blocked = [], [], []
    extraction_reviews = job/'cleanup-reviewed-extracts.json'
    reviewed_extracts = set(dj.load(extraction_reviews)) if extraction_reviews.is_file() else set()
    work = Path(config.get('work',job))
    extract_root = work/'zip-extract'
    for record in records:
        original = Path(record['original'])
        try:
            dj.require(original.is_file() and not original.is_symlink() and dj.sha(original)==record['sha256'],
                       f'Keep the working folders until this original ZIP is back in the source folder: {original.name}')
            archives.append(record)
        except (OSError,ValueError) as error:
            blocked.append(str(error))

    legacy = [r for r in records if r.get('layout')!='direct']
    if legacy and extract_root.exists():
        expected = {member_key(f"{r['directory']}/{path}"):digest
                    for r in legacy for path,digest in r['members'].items()}
        if not same_extracted_files(extract_root,expected):
            blocked.append('Files in the extracted ZIP folder changed. Keep that folder for review.')
        elif len(archives)==len(records):
            targets.append(str(extract_root))
    for record in archives:
        if record.get('layout')!='direct' or record.get('preexisting'):
            continue
        target = extracted_folder(work,record)
        if target.exists() or target.is_symlink():
            if same_extracted_files(target,record['members']):
                targets.append(str(target))
            else:
                blocked.append(f'Keep “{target.name}” because its files changed after extraction.')
    for record in archives:
        if record.get('layout')=='direct' or not config.get('input'):
            continue
        original = Path(record['original'])
        name,wrapped = original_folder(original)
        target = Path(config['input'])/name
        if not wrapped or name not in reviewed_extracts or not (target.exists() or target.is_symlink()):
            continue
        expected = {str(Path(path).relative_to(name)):digest
                    for path,digest in record['members'].items() if Path(path).parts[0]==name}
        if expected and same_extracted_files(target,expected):
            targets.append(str(target))
        else:
            blocked.append(f'Keep “{target.name}” because it differs from its original ZIP.')

    staged = Path(plan['staging'])
    if staged.exists():
        dj.require(staged == work/'songs-list' and not staged.is_symlink(), 'Unrecognized staging folder.')
        expected = {member_key(r['staged']):r['sha256'] for r in plan['files']}
        approvals = job/'cleanup-discard-approvals.json'
        approved_discards = dj.load(approvals) if approvals.is_file() else {}
        finals = {}
        library = Path(config['library']).resolve()
        for playlist in plan['playlists']:
            if not playlist.get('job'):
                continue
            child = Path(playlist['job'])
            consolidated = child/'consolidation-plan.json'
            if consolidated.is_file():
                for row in dj.load(consolidated):
                    final = Path(row['final']).resolve()
                    if final.is_relative_to(library) and final.is_file():
                        finals.setdefault(member_key(row['source']),set()).add(final)
        unverified = []
        for name, digest in inventory(staged).items():
            path = staged/name
            key = member_key(path)
            if path.name=='.DS_Store' or (expected.get(key)==digest and len(archives)==len(records)):
                continue
            try:
                candidates = finals.get(key,())
                choice = approved_discards.get(key)
                if choice and choice['staged_sha256']==digest and any(
                    str(final)==choice['final'] and dj.sha(final)==choice['final_sha256']
                    for final in candidates
                ):
                    continue
                if any(dj.sha(final)==digest or
                       (dj.audio_info(final)['mik']==dj.audio_info(path)['mik'] and
                        dj.decoded_audio_hash(final)==dj.decoded_audio_hash(path)) for final in candidates):
                    continue
            except (ValueError,OSError):
                pass
            unverified.append(name)
        if unverified:
            blocked.extend(f'Keep songs-list/{name} until a recovery copy is verified.' for name in unverified)
        else:
            targets.append(str(staged))

    pn_backups = verified_pn_backups(job,plan)
    if pn_backups:
        pn_root = dj.load(job/'pn-backup-baseline.json')['folder']
        referenced_backups = {batch.canonical_name(path) for path in
                              batch.cleanup_check(collection,pn_root)['references']}
        pn_backups = [row for row in pn_backups
                      if batch.canonical_name(Path(row['path']).resolve()) not in referenced_backups]
    for candidate in targets:
        references = batch.cleanup_check(collection,candidate)['references']
        if references:
            blocked.append(f'Traktor still references {Path(candidate).name}.')
    dj.require(dj.sha(collection)==before_collection, 'Traktor saved changes during cleanup review. Review again.')
    return dict(archives=archives,targets=targets,pn_backups=pn_backups,blocked=blocked)


def apply_cleanup(job, config, plan, approved, trash):
    if (job/'cleanup-completed.json').is_file():
        return dj.load(job/'cleanup-completed.json')
    current = cleanup_plan(job,config,plan)
    dj.require(current==approved and not current['blocked'], 'Cleanup evidence changed. Review the batch again.')
    # Check the collection once more just before moving the owned work.
    for target in current['targets']:
        dj.require(not batch.cleanup_check(config['collection'],target)['references'],
                   f'Traktor still references {Path(target).name}.')
        trash(Path(target))
        dj.require(not Path(target).exists(), f'Could not verify that {Path(target).name} moved to Trash.')
    trashed_backups = []
    if current['pn_backups']:
        pn_root = Path(dj.load(job/'pn-backup-baseline.json')['folder'])
        referenced = {batch.canonical_name(path) for path in
                      batch.cleanup_check(config['collection'],pn_root)['references']}
        for row in current['pn_backups']:
            path = Path(row['path'])
            dj.require(not path.is_symlink() and path.resolve().is_relative_to(pn_root)
                       and batch.canonical_name(path.resolve()) not in referenced
                       and dj.sha(path)==row['sha256'],
                       f'This Platinum Notes backup changed or is in use: {path.name}')
            trash(path)
            dj.require(not path.exists(), f'Could not verify that {path.name} moved to Trash.')
            trashed_backups.append(str(path))
    originals = []
    for record in current['archives']:
        original = Path(record['original'])
        dj.require(original.is_file() and dj.sha(original)==record['sha256'],
                   f'The original ZIP is unavailable after cleanup: {original.name}')
        originals.append(str(original))
    result = dict(originals=originals,trashed=current['targets'],pn_backups_trashed=trashed_backups)
    dj.write(job/'cleanup-completed.json',result)
    return result
