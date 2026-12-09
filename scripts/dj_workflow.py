"""DJ workflow v0.1. Deterministic helpers; human decisions remain in the chat.

Run with the project's scripts/dj_python.sh launcher. Mutations have separate commands.
"""
from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
import copy
import hashlib
from functools import wraps
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import uuid
import unicodedata
import zipfile
from dataclasses import asdict
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET

VERSION = '0.3.0'
AUDIO = {'.mp3', '.m4a', '.wav', '.aif', '.aiff', '.aac', '.ogg'}
SETTINGS_FILE = Path(os.environ.get('ARRIE_IMPORT_SETTINGS', str(
    Path.home()/'.config/arrie-import-playlist/settings.json'))).expanduser()


def configured_path(key, default):
    settings = json.loads(SETTINGS_FILE.read_text()) if SETTINGS_FILE.is_file() else {}
    return Path(settings.get(key, default)).expanduser()


DEFAULT_LIBRARY = configured_path('library','/Volumes/DJ Music/GIG_Music')
DEFAULT_PROJECT = Path(os.environ.get('DJ_ARRIE_PROJECT_ROOT', Path(__file__).resolve().parents[1])).expanduser()
DEFAULT_INDEX = DEFAULT_PROJECT/'data/gig-music-index'
sys.path.insert(0, str(Path(__file__).parent / 'vendor'))


def with_job_waveform_scratch(function):
    """Remove regenerable waveforms at command exit."""
    @wraps(function)
    def run(*args, **kwargs):
        with tempfile.TemporaryDirectory(prefix='.dj-arrie-waveforms-',dir=os.environ.get('DJ_ARRIE_INTAKE_SCRATCH')) as scratch:
            return function(*args, **kwargs, scratch=Path(scratch))
    return run


def require(condition, message):
    if not condition:
        raise ValueError(str(message))


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.writing')
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    temp.replace(path)


def load(path):
    return json.loads(Path(path).read_text())


def clean_name(name, title='', preserve_order=False):
    p = Path(name)
    stem = re.sub(r'_PN$', '', p.stem, flags=re.I)
    # Confirmed sorting/download codes, matched case-sensitively. Do not strip
    # arbitrary initials: AP Dhillon, DJ names and unknown codes retain identity.
    stem = re.sub(r'^(?:ad|ai|ak|aw|ax|az|bc|bt|bv|bw|bz|cb|cc|cg|ck|cm)-', '', stem)
    stem = re.sub(r'^(?:1[0-2]|[1-9])[AB]-\d{2,3}-', '', stem)
    if not preserve_order:
        match = re.match(r'^(\d+)([.\s-]+)(.+)$', stem)
        if match:
            number, separator, rest = match.groups()
            # Plain title numbers (12 Months, 3 Shaukk) need evidence, not guessing.
            title_has_number = title.strip().casefold().startswith(number + ' ')
            metadata_confirms = bool(title) and normalize(rest).startswith(normalize(title)[:12])
            if not title_has_number and ('.' in separator or '-' in separator or 60 <= int(number) <= 200 or metadata_confirms):
                stem = rest
    suffix = re.search(r'(?:-\d+)+$', stem)
    semantic_version = bool(re.search(r'\b(?:part|vol(?:ume)?|version)[ -]\d+$', stem, re.I))
    title_confirms_suffix = bool(suffix and title.strip().endswith(suffix.group()) and normalize(stem).endswith(normalize(title)))
    if not semantic_version and not title_confirms_suffix:
        stem = re.sub(r'(?:-\d+)+$', '', stem)
    stem = re.sub(r'[,. _]+', ' ', stem)
    stem = re.sub(r'[\x00-\x1f/\\:*?"<>|]+', ' ', stem)
    stem = re.sub(r'\s+', ' ', stem).strip(' -')
    require(stem, 'Filename cleanup produced an empty name')
    return stem + p.suffix.lower()


def normalize(value):
    return ''.join(c for c in value.casefold() if c.isalnum())


def safe_extract(archive, destination):
    destination = Path(destination).resolve()
    require(not destination.exists(), 'Extraction destination already exists; use a new job')
    with zipfile.ZipFile(archive) as z:
        seen = set()
        total = 0
        for entry in z.infolist():
            name = entry.filename
            parts = PurePosixPath(name).parts
            require(not name.startswith('/') and '\\' not in name and '..' not in parts and not re.match(r'^[A-Za-z]:', name), ('Unsafe ZIP path', name))
            require(not stat.S_ISLNK(entry.external_attr >> 16), ('ZIP symlink', name))
            folded = unicodedata.normalize('NFC',name.rstrip('/')).casefold()
            require(folded not in seen, ('Duplicate/case-colliding ZIP member', name))
            seen.add(folded)
            total += entry.file_size
            require(total <= 100 * 1024**3, 'Archive exceeds 100 GiB; inspect before extracting')
        # All members are checked before the first write.
        destination.mkdir(parents=True)
        z.extractall(destination)
    return destination


def export_root(path):
    path = Path(path).resolve()
    hits = [p for p in path.rglob('export.pdb') if p.parent.name.casefold() == 'rekordbox' and p.parent.parent.name.casefold() == 'pioneer']
    require(len(hits) == 1, ('Expected one Pioneer export.pdb', hits))
    root = hits[0].parents[2]
    require((root / 'Contents').is_dir(), 'Expected Contents next to PIONEER')
    return root


def extract_in_working_folder(archive):
    """ZIP parent is the user's scratchpad; never silently use project output."""
    archive = Path(archive).resolve()
    work = archive.parent
    temporary = work / ('.dj-unpack-' + uuid.uuid4().hex)
    safe_extract(archive, temporary)
    children = [p for p in temporary.iterdir() if p.name not in {'__MACOSX', '.DS_Store'}]
    require(children, 'Empty archive')
    for child in children:
        require(not (work/child.name).exists(), ('Extraction would overwrite an existing working-folder entry', work/child.name))
    for child in children:
        child.rename(work/child.name)
    shutil.rmtree(temporary)
    return export_root(work)


def analysis_tag(path, tag):
    """Read only the required ANLZ section and keep legacy/waveform records isolated."""
    from pyrekordbox.anlz.tags import TAGS
    data = Path(path).read_bytes()
    require(len(data) >= 12 and data[:4] == b'PMAI', ('Invalid analysis header', path))
    cursor, end = struct.unpack_from('>II', data, 4)
    require(12 <= cursor <= end == len(data), ('Invalid analysis length', path))
    records = []
    while cursor < end:
        require(end - cursor >= 12, ('Incomplete analysis section', path))
        kind, header, size = struct.unpack_from('>4sII', data, cursor)
        require(12 <= header <= size <= end-cursor, ('Invalid analysis section length', path))
        if kind == tag.encode('ascii'):
            records.append(TAGS[tag](data[cursor:cursor+size]))
        cursor += size
    return records


def read_source_analysis(rows, root):
    for row in rows:
        path = Path(root).resolve()/row['analyze_path'].lstrip('/')
        require(path.resolve().is_relative_to((Path(root)/'PIONEER').resolve()), ('Analysis path outside PIONEER', path))
        dat = analysis_tag(path, 'PQTZ')
        require(len(dat) == 1, ('Missing or ambiguous beatgrid', row['title']))
        grid = dat[0].content.entries
        require(len({beat.tempo for beat in grid}) == 1 and any(beat.beat == 1 and beat.tempo > 0 for beat in grid),
                ('Variable or unsupported beatgrid', row['title']))
        cue_banks = analysis_tag(path.with_suffix('.EXT'), 'PCO2')
        require(cue_banks, ('Extended cue data missing', row['title']))
        for bank in cue_banks:
            for cue in bank.content.entries:
                require(0 <= cue.hot_cue <= 8 and (cue.type != 2 or cue.loop_time > cue.time),
                        ('Invalid source hotcue or loop', row['title'], cue.hot_cue))


def source_playlist(root, selection=None):
    from rekordbox_pdb import Database
    database = Database.from_file(Path(root) / 'PIONEER/rekordbox/export.pdb')
    playlists = [p for p in database.playlist_tree if not p.is_folder]
    selected = [p for p in playlists if p.name == selection or str(p.id) == str(selection)] if selection is not None else playlists
    require(len(selected) == 1, ('Select one playlist explicitly', [(p.id, p.name) for p in playlists]))
    playlist = selected[0]
    entries = sorted([e for e in database.playlist_entries if e.playlist_id == playlist.id], key=lambda e: e.entry_index)
    require(entries, 'Empty source playlist')
    tracks = {t.id: t for t in database.tracks}
    rows = []
    all_audio = [p for p in (Path(root) / 'Contents').rglob('*') if p.is_file() and p.suffix.lower() in AUDIO]
    for order, entry in enumerate(entries, 1):
        t = tracks[entry.track_id]
        path = (Path(root) / t.file_path.lstrip('/')).resolve()
        require(path.is_relative_to((Path(root)/'Contents').resolve()), ('Source path escapes Contents', t.file_path))
        recovery = None
        if not path.is_file():
            normalize_path = lambda value: unicodedata.normalize('NFC', str(value)).replace('\xa0', ' ')
            canonical = t.file_path.lstrip('/')
            matches = [p for p in all_audio if normalize_path(p.relative_to(root)) == normalize_path(canonical)]
            if len(matches) == 1:
                require(abs(audio_info(matches[0])['duration']-t.duration) <= 1.1, ('Normalized path duration mismatch', t.filename))
                recovery = 'unique_normalized_full_path_and_duration'
            if not matches:
                matches = [p for p in all_audio if p.name == t.filename]
            if not matches:
                # Some ZIP producers replace individual Unicode/$ characters with U+FFFD.
                # Require the ENTIRE relative path to match, with only those positions masked.
                canonical = t.file_path.lstrip('/')
                matches = [p for p in all_audio if '\ufffd' in str(p.relative_to(root)) and
                           re.fullmatch(''.join('.' if c == '\ufffd' else re.escape(c) for c in str(p.relative_to(root))), canonical)]
                if len(matches) == 1:
                    require(abs(audio_info(matches[0])['duration']-t.duration) <= 1.1, ('Encoded-path duration mismatch', t.filename))
                    recovery = 'unique_full_path_replacement_character_match_and_duration'
            require(len(matches) == 1, ('Missing/ambiguous source file', t.filename))
            path = matches[0]
        require(path.is_file() and path.resolve().is_relative_to((Path(root)/'Contents').resolve()), ('Unusable source path', path))
        rows.append(dict(order=order, track_id=t.id, original_filename=t.filename, title=t.title, source=str(path), analyze_path=t.analyze_path, source_path_recovery=recovery))
    return playlist.name, rows


def stage(source, job, selection=None, preserve_order=False, reader=source_playlist, filename_map=None,
          library=None, collection=None, process_ids=(), *, staging_root=None):
    job = Path(job).resolve()
    require(not (job / 'manifest.json').exists(), 'Job already exists; resume from its manifest')
    job.mkdir(parents=True, exist_ok=True)
    source = Path(source).resolve()
    is_zip = source.is_file() and source.suffix.lower() == '.zip'
    root = extract_in_working_folder(source) if is_zip else export_root(source)
    work = Path(staging_root).resolve() if staging_root else (source.parent if is_zip else root.parent)
    name, rows = reader(root, selection)
    if reader is source_playlist:
        read_source_analysis(rows, root)
    flatten = work / 'songs-list'
    require(not flatten.exists(), 'songs-list already exists; resume or resolve before mixing jobs')
    overrides = {} if filename_map is None else load(filename_map)
    require(isinstance(overrides, dict), 'Filename map must be an object keyed by numeric Pioneer track ID')
    unknown = set(overrides) - {str(row['track_id']) for row in rows}
    require(not unknown, ('Filename-map IDs not in selected playlist', sorted(unknown)))
    for row in rows:
        row['source_sha256'] = sha(row['source'])
    if library:
        plan = intake_delta(rows, library, job, collection, process_ids)
        for row, decision in zip(rows, plan['rows']):
            row['intake'] = decision
    else:
        require(not collection and not process_ids, 'Intake decisions require a library')
    used = set()
    for row in rows:
        intake = row.get('intake', {})
        if intake.get('action') == 'reuse':
            row.update(staged=intake['path'], prepared_sha256=intake['sha256'])
            continue
        if intake.get('action') == 'review':
            row['staged'] = None
            continue
        track_id = str(row['track_id'])
        if track_id in overrides:
            filename = overrides[track_id]
            require(isinstance(filename, str) and filename
                    and filename == filename.strip() and not filename.startswith('.')
                    and not any(character in filename for character in '/\\:\x00')
                    and Path(filename).suffix.lower() == Path(row['original_filename']).suffix.lower(),
                    ('Invalid mapped filename; use a basename with the original extension', track_id, filename))
            row['explicit_filename'] = filename
        else:
            filename = clean_name(row['original_filename'], row['title'], preserve_order)
        require(filename.casefold() not in used, ('Flattened filename collision; resolve explicitly', filename))
        used.add(filename.casefold())
        row['staged'] = str(flatten / filename)
    manifest = dict(version=VERSION, status='staging_planned', source_input=str(source), working_directory=str(work), source_export=str(root), playlist_name=name, staging_folder=str(flatten), tracks=rows)
    write(job / 'manifest.json', manifest)
    flatten.mkdir()
    for row in rows:
        if row.get('intake', {}).get('action', 'process') == 'process':
            copy_exclusive(row['source'], row['staged'], row['source_sha256'])
    if library:
        manifest['intake_counts'] = plan['counts']
    manifest['status'] = ('awaiting_manual_pn_mik' if not library or plan['counts']['process']
                          else 'awaiting_intake_review' if plan['counts']['review']
                          else 'ready_for_duplicate_audit')
    write(job / 'manifest.json', manifest)
    write(job / 'source-playlist.json', dict(name=name, count=len(rows), tracks=rows))
    return manifest


def copy_exclusive(source, target, expected_hash):
    source, target = Path(source), Path(target)
    require(source.is_file() and not source.is_symlink(), source)
    require(not target.exists(), ('Destination exists', target))
    require(sha(source) == expected_hash, ('Source changed', source))
    with source.open('rb') as src, target.open('xb') as dst:
        shutil.copyfileobj(src, dst, 1024 * 1024)
    shutil.copystat(source, target)
    require(sha(target) == expected_hash and sha(source) == expected_hash, ('Copy hash mismatch', target))


def read_audio_metadata(path, *, easy=True):
    from mutagen import File
    try:
        audio = File(path)
        require(audio is not None and audio.info.length > 0, ('Invalid audio', path))
        simple = File(path,easy=True).tags if easy else None
        return audio.info,audio.tags or {},simple or {}
    except UnicodeDecodeError:
        if Path(path).suffix.casefold()!='.mp3':
            raise
        # A malformed encoder identifier can make Mutagen reject an otherwise
        # readable MP3. Probe the MPEG stream and read its ID3 tags independently.
        import imageio_ffmpeg
        from mutagen.easyid3 import EasyID3
        from mutagen.id3 import ID3, ID3NoHeaderError
        from types import SimpleNamespace
        probe = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-hide_banner',
                                '-i',str(path),'-map','0:a:0','-t','0','-f','null','-'],
                               capture_output=True,text=True,encoding='utf-8',errors='replace')
        duration = re.search(r'Duration: (\d+):(\d+):([\d.]+)',probe.stderr)
        stream = re.search(r'Audio: mp3[^\n]*?, (\d+) Hz, (mono|stereo)(?:,|\s|$)',probe.stderr)
        require(probe.returncode==0 and duration and stream, ('Cannot read MP3 stream', path))
        hours, minutes, seconds = map(float,duration.groups())
        info = SimpleNamespace(length=hours*3600+minutes*60+seconds,
                               sample_rate=int(stream[1]),channels=1 if stream[2]=='mono' else 2)
        require(info.length>0, ('Invalid audio duration', path))
        try:
            return info,ID3(path),EasyID3(path) if easy else {}
        except ID3NoHeaderError:
            return info,{},{}


def audio_info(path):
    info,tags,easy = read_audio_metadata(path)
    comments = [str(value) for key, value in tags.items()
                if str(key).casefold() in {'comment', '\xa9cmt'} or str(key).casefold().startswith('comm:')]
    match = next((m for c in comments if (m := re.search(r'\b((?:1[0-2]|[1-9])[AB])\s*-\s*(\d+)\b', c, re.I))), None)
    mik = f'{match.group(1).upper()} - {match.group(2)}' if match else ''
    return dict(duration=info.length,title=' '.join(easy.get('title',[])),
                artist=' '.join(easy.get('artist',[])),mik=mik)


def intake_labels(*values):
    return {
        label for value in values
        if (label := normalize(re.sub(r'\s*[-–]?\s*\([\w.-]+\.(?:com|in|net|org)\)\s*$', '', value, flags=re.I)))
    }


@with_job_waveform_scratch
def intake_delta(rows, library, job, collection=None, process_ids=(), *, scratch, progress=None):
    """Find prepared copies before making any PN/MIK working copies."""
    from mutagen import MutagenError
    library, job = Path(library).resolve(), Path(job).resolve()
    require(library.is_dir(), ('Music library missing', library))
    known = collection_index(collection) if collection else {}
    forced = set(map(str, process_ids))
    require(forced <= {str(row['track_id']) for row in rows}, 'Process exception ID outside selected playlist')
    inventory, errors = [], []
    for path in library.rglob('*'):
        relative = path.relative_to(library)
        if (path.suffix.lower() not in AUDIO or path.is_symlink() or not path.is_file()
                or any(part.startswith('.') or 'backup' in part.casefold() for part in relative.parts[:-1])):
            continue
        try:
            metadata = audio_info(path)
            inventory.append(dict(path=str(path), labels=intake_labels(metadata['title'], path.stem), **metadata))
        except (ValueError, OSError, MutagenError) as error:
            errors.append(dict(path=str(path), error=str(error)))
    require(inventory, 'No readable library audio; check the library path before staging')
    inventory.sort(key=lambda item: item['duration'])
    durations = [item['duration'] for item in inventory]
    results = []
    assigned = set()
    for number, row in enumerate(rows,1):
        if progress:
            progress(number,row,None)
        source = Path(row['source'])
        source_hash = sha(source)
        require(source_hash == row.get('source_sha256', source_hash), ('Reference source changed during intake', source))
        audio = audio_info(source)
        duration = audio['duration']
        labels = intake_labels(row['title'], audio['title'], source.stem)
        nearby = inventory[bisect_left(durations, duration-3):bisect_right(durations, duration+3)]
        candidates = [c for c in nearby if abs(c['duration']-duration) <= .25 or labels & c['labels']]
        candidates.sort(key=lambda c: (
            not bool(labels & c['labels']),
            c['path'] not in known, abs(c['duration']-duration), c['path'],
        ))
        decision = dict(track_id=row['track_id'], order=row['order'], title=row['title'],
                        action='process', reason='no verified library recording')
        if str(row['track_id']) in forced:
            decision['reason'] = 'explicit process exception'
        else:
            unready = None
            decoded_source = None
            for other in candidates:
                path = Path(other['path'])
                try:
                    target_hash = sha(path)
                    evidence = (dict(supported=True, byte_identical=True, offset_ms=0)
                                if source_hash == target_hash else compare_paths(source, path, scratch))
                    if not evidence['supported']:
                        if decoded_source is None:
                            decoded_source = decode_mono(source, 4000)
                        evidence = compare_intake_windows(decoded_source, decode_mono(path, 4000))
                except (ValueError, OSError) as error:
                    errors.append(dict(path=str(path), track_id=row['track_id'], error=str(error)))
                    continue
                if not evidence['supported']:
                    continue
                match = dict(path=str(path), sha256=target_hash, evidence=evidence,
                             saved_collection_entries=len(known.get(str(path), [])), mik=other['mik'])
                timing_review = evidence.get('timing_review_required') or abs(evidence['offset_ms']) > 100
                if timing_review or not other['mik'] or str(path) in assigned:
                    if timing_review:
                        match['review_reason'] = 'verified recording has different edition timing; review cues and grid before reuse'
                    else:
                        match['review_reason'] = ('verified duplicate has no readable MIK key/energy' if not other['mik']
                                                  else 'library path already assigned to another source slot')
                    unready = unready or match
                    continue
                decision.update(match,action='reuse',reason='verified recording with existing MIK key/energy')
                assigned.add(str(path))
                break
            if decision['action'] != 'reuse' and unready:
                reason = unready.pop('review_reason')
                decision.update(unready,action='review',reason=reason)
        results.append(decision)
        if progress:
            progress(number,row,decision)
        print('Intake', row['order'], '/', len(rows), decision['action'], flush=True)
    counts = {name:sum(r['action']==name for r in results) for name in ('reuse','process','review')}
    report = dict(library=str(library), collection=str(collection) if collection else None,
                  counts=counts, rows=results, read_errors=errors)
    write(job/'intake-delta.json', report)
    return report


def decode_mono(path, rate):
    import imageio_ffmpeg
    path = Path(path)
    before = path.stat()
    result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-v', 'error', '-i', str(path),
                             '-vn', '-ac', '1', '-ar', str(rate), '-f', 'f32le', '-'], capture_output=True)
    require(result.returncode == 0, (str(path), result.stderr.decode(errors='replace')))
    after = path.stat()
    require((before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns),
            ('Audio changed during decoding', path))
    return result.stdout


def compare_intake_windows(source, candidate):
    """Verify a named candidate using consistently aligned audio across the recording."""
    import numpy as np
    rate = 4000
    x, y = (np.frombuffer(signal, dtype='<f4') for signal in (source, candidate))
    common = min(len(x), len(y))
    duration_delta = abs(len(x)-len(y)) / rate
    length = min(5*rate, common//8)
    if length < rate//2 or duration_delta > 3 or not np.isfinite(x).all() or not np.isfinite(y).all():
        return dict(supported=False)
    checks = []
    for fraction in (.12, .30, .50, .70, .88):
        start = int((common-length)*fraction)
        a = x[start:start+length].astype(float)
        a -= a.mean()
        energy = np.dot(a, a)
        if energy <= 1e-12:
            return dict(supported=False)
        first = max(0, start-3*rate)
        b = y[first:start+length+3*rate].astype(float)
        size = 1 << (len(a)+len(b)-2).bit_length()
        cross = np.fft.irfft(np.fft.rfft(b, size)*np.conj(np.fft.rfft(a, size)), size)[:len(b)-length+1]
        total, squared = np.r_[0, np.cumsum(b)], np.r_[0, np.cumsum(b*b)]
        variance = squared[length:] - squared[:-length] - (total[length:]-total[:-length])**2/length
        scores = cross / np.sqrt(energy*np.maximum(variance, 1e-12))
        best = int(scores.argmax())
        checks.append(dict(correlation=float(scores[best]), offset_ms=(first+best-start)*1000/rate))
    offsets = [check['offset_ms'] for check in checks]
    offset, spread = float(np.median(offsets)), max(offsets)-min(offsets)
    scores = [check['correlation'] for check in checks]
    return dict(supported=min(scores) >= .85 and sum(score >= .90 for score in scores) >= 4 and spread <= 2,
                timing_review_required=duration_delta > .20 or abs(offset) > 100,
                duration_delta_seconds=duration_delta, offset_ms=offset, offset_spread_ms=spread, checks=checks)


def features(path, cache, expanded=False, known_hash=None, expected_stat=None):
    import numpy as np
    path = Path(path)
    if known_hash and expected_stat:
        st = path.stat()
        require((st.st_size, st.st_mtime_ns) == tuple(expected_stat), ('Indexed file changed; refresh index', path))
        h = known_hash
    else: h = sha(path)
    target = Path(cache) / (h + ('-expanded' if expanded else '') + '.npz')
    if target.exists():
        # Imported older caches sampled at different absolute positions. Do not
        # compare mismatched windows as though they were aligned. Retain them and
        # normalize this one file's cache once, without touching the audio.
        with np.load(target) as data:
            n = int(data['samples']); size = min(32000 if expanded else 24000, n)
            fractions = np.linspace(.05, .95, 11) if expanded else [.2, .5, .8]
            expected = [int((n-size)*f) for f in fractions]
            compatible = 'starts' in data.files and list(data['starts']) == expected
        if not compatible:
            legacy = target.with_name(h+'-legacy.npz')
            if not legacy.exists(): shutil.copyfile(target, legacy)
            target.unlink()
    if not target.exists():
        audio = decode_mono(path, 8000)
        samples = np.frombuffer(audio, dtype='<f4')
        require(len(samples) >= 800 and np.isfinite(samples).all(), ('Empty/nonfinite audio', path))
        size = min(32000 if expanded else 24000, len(samples))
        fractions = np.linspace(.05, .95, 11) if expanded else [.2, .5, .8]
        starts = [int((len(samples) - size) * f) for f in fractions]
        env = np.sqrt(np.mean(samples[:len(samples)//80*80].reshape(-1, 80)**2, axis=1))
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.stem+'.writing.npz')
        np.savez_compressed(temporary, windows=np.stack([samples[s:s+size] for s in starts]), starts=starts, envelope=env, samples=len(samples), mono_hash=np.array(hashlib.sha256(audio).hexdigest()))
        temporary.replace(target)
    with np.load(target) as data:
        return {k: data[k] for k in data.files}


def compare_audio(a, b):
    import numpy as np
    checks = []
    for x, y, sa, sb in zip(a['windows'], b['windows'], a['starts'], b['starts']):
        n = min(len(x), len(y))
        x, y = x[:n].astype(float), y[:n].astype(float)
        x -= x.mean(); y -= y.mean()
        if np.std(x) < 1e-9 or np.std(y) < 1e-9:
            return dict(supported=False, reason='Silent or constant comparison window')
        size = 1 << (2*n-1).bit_length()
        values = np.fft.irfft(np.fft.rfft(y, size) * np.conj(np.fft.rfft(x, size)), size)
        lags = np.arange(-min(800, n//4), min(800, n//4)+1)
        lag = int(lags[np.argmax(values[lags % size])])
        xx = x[max(0, -lag):min(n, n-lag)]; yy = y[max(0, lag):min(n, n+lag)]
        checks.append(dict(correlation=float(np.corrcoef(xx, yy)[0, 1]), offset_ms=float((int(sb)-int(sa)+lag)/8)))
    offsets = [x['offset_ms'] for x in checks]
    spread = max(offsets)-min(offsets)
    duration_delta = abs(int(a['samples'])-int(b['samples']))/8000
    lag = int(round(float(np.median(offsets))/10))
    ea, eb = a['envelope'][max(0, -lag):], b['envelope'][max(0, lag):]
    count = min(len(ea), len(eb)); ea, eb = ea[:count], eb[:count]
    envelope = float(np.corrcoef(ea, eb)[0, 1]) if count > 2 and np.std(ea) > 1e-9 and np.std(eb) > 1e-9 else 0.
    return dict(supported=min(x['correlation'] for x in checks) >= .90 and spread <= 2 and duration_delta <= .2 and envelope >= .90,
                duration_delta_seconds=duration_delta, offset_ms=float(np.median(offsets)), offset_spread_ms=spread, checks=checks,
                envelope_correlation=envelope,
                decoded_mono_equal=str(a['mono_hash']) == str(b['mono_hash']))


def compare_paths(source, processed, cache):
    initial = compare_audio(features(source, cache), features(processed, cache))
    checks = initial.get('checks', [])
    # One locally altered window is not proof of wrong/damaged audio. Require
    # independent, longer windows across the track before accepting correspondence.
    if not initial['supported'] and initial.get('duration_delta_seconds', 999) <= .15 and initial.get('offset_spread_ms', 999) <= 2 and initial.get('envelope_correlation', 0) >= .90 and sum(c['correlation'] >= .9 for c in checks) >= 2:
        expanded = compare_audio(features(source, cache, expanded=True), features(processed, cache, expanded=True))
        if expanded['supported']:
            expanded['screening_evidence'] = initial
            expanded['review_method'] = '11 longer windows, stable measured delay and full-track envelope'
            return expanded
    return initial


PN_UNCHANGED_MESSAGE = 'Tags changed but decoded audio matches original; PN processing is unconfirmed'


def compare_processed_audio(source, processed, scratch):
    evidence = compare_paths(source, processed, scratch)
    if not evidence.get('supported'):
        alternate = compare_intake_windows(decode_mono(source, 4000), decode_mono(processed, 4000))
        if alternate.get('supported') and not alternate.get('timing_review_required'):
            return {**alternate, 'method': 'five_aligned_windows', 'initial_check': evidence}
    return evidence


def decoded_audio_hash(path):
    """Hash the complete native-channel PCM stream and retain its format."""
    import imageio_ffmpeg
    info,_,_ = read_audio_metadata(path,easy=False)
    result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-v', 'error', '-xerror',
                             '-i', str(path), '-map', '0:a:0', '-c:a', 'pcm_f32le',
                             '-f', 'hash', '-hash', 'sha256', '-'], capture_output=True, check=True)
    return (info.sample_rate, info.channels, result.stdout.strip().decode('ascii'))


@with_job_waveform_scratch
def finish_plan(job, allow_original=(), pn_only=False, allow_missing_mik=(), allow_unchanged_audio=(), *, scratch, progress=None):
    job = Path(job); manifest = load(job / 'manifest.json'); rows = []; problems = []
    ids = {str(row['track_id']) for row in manifest['tracks']}
    original_ids, missing_mik_ids = set(map(str, allow_original)), set(map(str, allow_missing_mik))
    unchanged_ids = set(map(str, allow_unchanged_audio))
    require((original_ids | missing_mik_ids | unchanged_ids) <= ids, 'Approval references unknown source track ID')
    for number,row in enumerate(manifest['tracks'],1):
        if progress:
            progress(number,row)
        require(sha(row['source']) == row['source_sha256'], ('Reference source changed; coordinate before processing', row['source']))
        intake = row.get('intake', {})
        if intake.get('action') == 'review':
            problems.append(dict(track_id=row['track_id'], reason=intake['reason'], path=intake['path']))
            continue
        if intake.get('action') == 'reuse':
            require(sha(intake['path']) == intake['sha256'], ('Reused library audio changed', intake['path']))
            rows.append(dict(track_id=row['track_id'], processed=intake['path'], final=intake['path'],
                             processed_sha256=intake['sha256'], backup=None, original_exception=False,
                             mik=intake['mik'], evidence=intake['evidence'], intake_reuse=True))
            continue
        staged = Path(row.get('unprocessed_staging', row['staged'])); pn = staged.with_name(staged.stem + '_PN' + staged.suffix)
        original_allowed = str(row['track_id']) in original_ids
        unchanged_allowed = str(row['track_id']) in unchanged_ids
        missing_mik_allowed = original_allowed or str(row['track_id']) in missing_mik_ids
        chosen = staged if original_allowed or not pn.is_file() else pn
        if not chosen.is_file() or (chosen == staged and not original_allowed and sha(staged) == row.get('staged_original_sha256', row['source_sha256'])):
            problems.append(dict(track_id=row['track_id'], reason='PN output missing or identical to original')); continue
        try:
            info = audio_info(chosen)
            # A complete decode with fatal decoder errors enabled is distinct from correspondence.
            import imageio_ffmpeg
            decoded = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-v', 'error', '-xerror',
                                      '-i', str(chosen), '-map', '0:a:0', '-f', 'null', '-'], capture_output=True)
            require(decoded.returncode == 0, decoded.stderr.decode(errors='replace'))
            evidence = compare_processed_audio(row['source'], chosen, scratch)
            if chosen == staged and not original_allowed and evidence.get('decoded_mono_equal'):
                if unchanged_allowed:
                    require(decoded_audio_hash(row['source']) == decoded_audio_hash(chosen),
                            'Approved unchanged audio differs from the original decoded audio')
                else:
                    problems.append(dict(track_id=row['track_id'], reason='Processed audio validation failed',
                                         detail=PN_UNCHANGED_MESSAGE, code='pn_unchanged',
                                         path=str(chosen), mik=info['mik']))
                    continue
        except Exception as error:
            problems.append(dict(track_id=row['track_id'], reason='Processed audio validation failed', detail=str(error)))
            continue
        # PN can change dynamics; stable delay + strong full-track envelope/individual windows needs review below .90.
        if evidence.get('duration_delta_seconds', 999) > .15 or evidence.get('offset_spread_ms', 999) > 2 or min([x['correlation'] for x in evidence.get('checks', [])] or [0]) < .80:
            problems.append(dict(track_id=row['track_id'], reason='Processed audio mismatch/damage', evidence=evidence)); continue
        if not info['mik'] and not missing_mik_allowed and not pn_only:
            problems.append(dict(track_id=row['track_id'], reason='MIK comment missing; manual MIK or explicit exception required'))
        if chosen == pn and staged.is_file() and pn.is_file() and sha(staged) != row.get('staged_original_sha256', row['source_sha256']):
            # MIK may update originals' tags too; allow that only if decoded audio is identical.
            old_audio = features(row['source'], scratch)
            updated = features(staged, scratch)
            require(str(old_audio['mono_hash']) == str(updated['mono_hash']), ('Staged original audio changed; investigate before backup', staged))
        rows.append(dict(track_id=row['track_id'], processed=str(chosen), final=str(staged), processed_sha256=sha(chosen), original_sha256=sha(staged) if staged.is_file() else None,
                         backup=str(job/'original-staged-backup'/staged.name), original_exception=original_allowed, missing_mik_approved=missing_mik_allowed and not info['mik'],
                         mode='original' if original_allowed else 'separate_output' if chosen == pn else 'in_place',
                         full_decode_ok=True, mik=info['mik'], evidence=evidence,
                         unchanged_audio_approved=unchanged_allowed and evidence.get('decoded_mono_equal',False)))
    result = dict(status='blocked' if problems else 'ready_for_promotion', rows=rows, problems=problems)
    write(job/'pn-plan.json', result)
    return result


def promote(job):
    job = Path(job); plan = load(job/'pn-plan.json'); manifest = load(job/'manifest.json')
    require(plan['status'] == 'ready_for_promotion', 'Resolve PN/MIK exceptions before promotion')
    require(not (job/'pn-completed.json').exists(), 'Already promoted; use completed manifest')
    # Preflight the entire batch before the first rename.
    for r in plan['rows']:
        require(sha(r['processed']) == r['processed_sha256'], ('PN changed since validation', r['processed']))
        if r.get('intake_reuse'):
            continue
        require(not Path(r['backup']).exists(), ('Backup exists', r['backup']))
        if r['processed'] != r['final'] and Path(r['final']).exists():
            require(sha(r['final']) == r['original_sha256'], ('Original changed', r['final']))
    done = []
    for r in plan['rows']:
        if r.get('intake_reuse'):
            done.append(r)
            continue
        processed, final, backup = map(Path, [r['processed'], r['final'], r['backup']])
        if processed != final:
            if final.exists():
                backup.parent.mkdir(parents=True, exist_ok=True); final.rename(backup)
            try:
                require(not final.exists(), ('Promotion target exists', final)); processed.rename(final)
            except Exception:
                if backup.exists() and not final.exists(): backup.rename(final)
                raise
        require(sha(final) == r['processed_sha256'], ('Promoted hash mismatch', final))
        done.append(r); write(job/'pn-journal.json', done)
    for row in manifest['tracks']:
        selected = next(r for r in done if r['track_id'] == row['track_id'])
        row['prepared_sha256'] = selected['processed_sha256']
        row['missing_mik_approved'] = selected.get('missing_mik_approved', selected['original_exception'] and not selected['mik'])
        if manifest.get('standalone') and Path(selected['backup']).is_file(): row['source'] = selected['backup']
    manifest['status'] = 'awaiting_manual_mik' if any(not r['mik'] and not (r['original_exception'] or r.get('missing_mik_approved')) for r in done) else 'ready_for_duplicate_audit'
    write(job/'manifest.json', manifest); write(job/'pn-completed.json', plan)
    return manifest


def adopt_folder(folder, job):
    """Scoped post-PN cleanup without a Pioneer export (e.g. ceremony tracks)."""
    folder, job = Path(folder).resolve(), Path(job).resolve()
    require(not (job/'manifest.json').exists(), 'Standalone job already exists')
    rows = []
    for pn in sorted(folder.iterdir()):
        if pn.suffix.lower() not in AUDIO or not re.search(r'_PN$', pn.stem, re.I): continue
        original = pn.with_name(pn.stem[:-3]+pn.suffix)
        require(original.is_file(), ('Standalone originals required for audio validation', original))
        require(not original.is_symlink() and not pn.is_symlink(), 'Symlink in standalone cleanup')
        rows.append(dict(order=len(rows)+1, track_id=len(rows)+1, original_filename=original.name,
                         title=original.stem, source=str(original), staged=str(original), source_sha256=sha(original)))
    require(rows, 'No PN/original pairs found; inspect instead of assuming processing is needed')
    m = dict(version=VERSION, status='awaiting_manual_pn_mik', source_input=str(folder), staging_folder=str(folder), working_directory=str(folder), standalone=True, tracks=rows)
    write(job/'manifest.json', m)
    return m


def clean_prepared(job, preserve_order=False):
    job = Path(job); m = load(job/'manifest.json')
    require((job/'pn-completed.json').is_file(), 'Validate/promote PN files before final cleanup')
    require(not (job/'audit.json').exists(), 'Cleanup after audit invalidates paths; create a reviewed revision first')
    plan = []; names = set()
    for row in m['tracks']:
        if row.get('intake', {}).get('action') == 'reuse':
            require(sha(row['staged']) == row['prepared_sha256'], ('Reused library audio changed', row['staged']))
            continue
        source = Path(row['staged'])
        target = source.with_name(row.get('explicit_filename') or clean_name(source.name, row['title'], preserve_order))
        require(str(target).casefold() not in names, ('Cleaned filename collision', target)); names.add(str(target).casefold())
        require(source == target or not target.exists(), ('Cleanup target exists', target))
        require(sha(source) == row['prepared_sha256'], ('Prepared file changed since promotion', source))
        plan.append(dict(track_id=row['track_id'], old=str(source), new=str(target), sha256=row['prepared_sha256']))
    write(job/'cleanup-plan.json', plan)
    completed = []
    by_id = {row['track_id']: row for row in m['tracks']}
    for r in plan:
        if r['old'] != r['new']:
            require(not Path(r['new']).exists(), ('Cleanup target appeared', r['new'])); Path(r['old']).rename(r['new'])
        require(sha(r['new']) == r['sha256'], 'Cleanup changed bytes')
        by_id[r['track_id']]['staged'] = r['new']
        completed.append(r)
        write(job/'cleanup-journal.json', completed)
    write(job/'manifest.json', m)
    return dict(renamed=sum(r['old'] != r['new'] for r in plan), tracks=len(plan))


def entry_path(entry):
    l = entry.find('LOCATION')
    return '/Volumes/' + l.get('VOLUME', '') + '/' + '/'.join([p[1:] if p.startswith(':') else p for p in l.get('DIR', '').split('/') if p and p != ':'] + [l.get('FILE', '')])


def entry_signature(entry):
    return entry.tag, tuple(sorted(entry.attrib.items())), tuple(entry_signature(c) for c in entry)


def cue_rows(entry):
    return [dict(type=q.get('TYPE'), hotcue=int(q.get('HOTCUE', '-1')), start=float(q.get('START', '0')), length=float(q.get('LEN', '0')), name=q.get('NAME', '')) for q in entry.findall('CUE_V2') if q.get('TYPE') != '4']


def cue_comparison(incoming, existing):
    """Compare same-button behavior, retaining missing markers and grid differences."""
    source = cue_rows(incoming); old = cue_rows(existing); remaining = list(old); pairs = []; missing = []
    for q in source:
        choices = [x for x in remaining if x['type'] == q['type'] and x['hotcue'] == q['hotcue']]
        if choices:
            selected = min(choices, key=lambda x: abs(x['start']-q['start'])); remaining.remove(selected)
            pairs.append(dict(slot=q['hotcue'], start_delta_ms=selected['start']-q['start'], length_delta_ms=selected['length']-q['length'], label_changed=selected['name'] != q['name']))
        else: missing.append(q)
    maximum = max([abs(p['start_delta_ms']) for p in pairs] or [0]); length = max([abs(p['length_delta_ms']) for p in pairs] or [0])
    if maximum > 500 or length > 50: severity = 'major'
    elif missing or remaining: severity = 'missing_extra_or_reassigned'
    elif maximum <= 50: severity = 'close'
    else: severity = 'moderate'
    grids = lambda e: [dict(q.attrib) for q in e.findall('CUE_V2') if q.get('TYPE') == '4']
    return dict(severity=severity, pairs=pairs, incoming_only=missing, existing_only=remaining, max_start_delta_ms=maximum,
                max_loop_length_delta_ms=length, incoming_bpm=incoming.find('TEMPO').get('BPM'), existing_bpm=existing.find('TEMPO').get('BPM'), incoming_grids=grids(incoming), existing_grids=grids(existing))


def base_nml(job):
    job = Path(job); m = load(job/'manifest.json')
    output = job/'source-conversion'
    if not (output/'playlist.nml').exists():
        mapping = [dict(track_id=r['track_id'], path=r['staged']) for r in m['tracks']]
        write(job/'prepared-source-slots.json', mapping)
        command = [sys.executable, str(Path(__file__).parent/'convert_pioneer_pdb_to_traktor.py'), '--source', m['source_export'], '--tracks', m['staging_folder'], '--output', str(output), '--name', m['playlist_name'], '--source-slots', str(job/'prepared-source-slots.json'), '--allow-missing-mik', '--playlist', m['playlist_name']]
        subprocess.run(command, check=True)
    return ET.parse(output/'playlist.nml').getroot()


def collection_index(path):
    root = ET.parse(path).getroot(); entries = {}
    for entry in root.findall('./COLLECTION/ENTRY'):
        entries.setdefault(entry_path(entry), []).append(entry)
    return entries


@with_job_waveform_scratch
def audit_library(job, library, collection, index=None, *, scratch, progress=None):
    from difflib import SequenceMatcher
    job, library, collection = Path(job), Path(library).resolve(), Path(collection).resolve()
    m = load(job/'manifest.json')
    require(m['status'] == 'ready_for_duplicate_audit', 'Complete post-PN validation first')
    require(not (job/'audit.json').exists(), 'Audit exists; preserve it and use a new revision job to refresh')
    before_collection = sha(collection)
    shutil.copyfile(collection, job/'collection-before.nml')
    existing = collection_index(job/'collection-before.nml')
    base = list(base_nml(job).find('COLLECTION'))
    inventory, errors = [], []
    index = Path(index).resolve() if index else (DEFAULT_INDEX if library == DEFAULT_LIBRARY else None)
    cache = index/'audio-cache' if index and not os.environ.get('DJ_ARRIE_INTAKE_SCRATCH') else scratch
    if index:
        import sqlite3
        subprocess.run([sys.executable, str(Path(__file__).parent/'index_gig_music.py'), '--library', str(library), '--collection', str(collection), '--index', str(index), '--project-root', str(DEFAULT_PROJECT)], check=True)
        with sqlite3.connect(index/'gig-music.sqlite') as connection:
            connection.row_factory = sqlite3.Row
            for row in connection.execute('SELECT * FROM files WHERE present=1'):
                if row['error']: errors.append(dict(path=row['path'], error=row['error'])); continue
                metadata = json.loads(row['metadata_json']); comments = '\n'.join(metadata.get('tags', {}).values())
                mik = next((line for line in comments.splitlines() if re.search(r'\b(?:1[0-2]|[1-9])[AB]\s*-\s*\d+', line)), '')
                inventory.append(dict(path=row['path'], size=row['size'], mtime_ns=row['mtime_ns'], sha256=row['sha256'], duration=metadata['duration'], title=metadata.get('title', ''), artist=metadata.get('artist', ''), mik=mik))
    else:
        for p in sorted(library.rglob('*')):
            if not p.is_file() or p.suffix.lower() not in AUDIO: continue
            require(not p.is_symlink(), ('Library symlink needs explicit scope', p))
            try:
                info = audio_info(p); st = p.stat()
                inventory.append(dict(path=str(p), size=st.st_size, mtime_ns=st.st_mtime_ns, **info))
            except Exception as error: errors.append(dict(path=str(p), error=str(error)))
    write(job/'library-inventory.json', dict(files=inventory, errors=errors))
    rows = []
    for number,(row,incoming) in enumerate(zip(m['tracks'], base),1):
        if progress:
            progress(number,row)
        require(sha(row['staged']) == row['prepared_sha256'], ('Prepared audio changed', row['staged']))
        si = audio_info(row['staged']); sf = features(row['staged'], cache); candidates = []
        wanted = [normalize(row['title']), normalize(Path(row['staged']).stem)]
        for other in inventory:
            names = [normalize(other['title']), normalize(Path(other['path']).stem)]
            duration = abs(si['duration']-other['duration'])
            similar = duration <= .2
            if not similar:
                for a in wanted:
                    for b in names:
                        if not a or not b: continue
                        matcher = SequenceMatcher(None, a, b)
                        if matcher.quick_ratio() >= .72 and matcher.ratio() >= .72: similar = True
            if not similar: continue
            try:
                evidence = compare_audio(sf, features(other['path'], cache, known_hash=other.get('sha256'), expected_stat=(other['size'], other['mtime_ns'])))
            except (ValueError, OSError) as error:
                errors.append(dict(path=other['path'], error=str(error), stage='candidate_audio_decode')); continue
            if not evidence['supported'] and sum(c['correlation'] >= .9 for c in evidence.get('checks', [])) >= 2:
                evidence = compare_paths(row['staged'], other['path'], cache)
            candidate = dict(path=other['path'], sha256=other.get('sha256') or sha(other['path']), evidence=evidence, cue_comparisons=[])
            if evidence['supported']:
                candidate['cue_comparisons'] = [cue_comparison(incoming, e) for e in existing.get(other['path'], [])]
            candidates.append(candidate)
        rows.append(dict(track_id=row['track_id'], order=row['order'], title=row['title'], candidates=candidates))
        print('Audited', row['order'], '/', len(m['tracks']), flush=True)
    require(sha(collection) == before_collection, 'Saved collection changed during audit; refresh before planning')
    result = dict(version=VERSION, library=str(library), collection=str(collection), collection_sha256=before_collection, index=str(index) if index else None, rows=rows, read_errors=errors)
    write(job/'audit.json', result)
    template = [dict(track_id=r['track_id'], action=None, path=None, metadata=None, candidates=[c['path'] for c in r['candidates'] if c['evidence']['supported']]) for r in rows]
    write(job/'decisions-template.json', template)
    m['status'] = 'awaiting_user_conflict_decisions'; write(job/'manifest.json', m)
    return result


def file_key(path):
    parts = Path(path).parts
    require(parts[1] == 'Volumes', 'Final Traktor library paths must be under /Volumes')
    return parts[2] + '/' + ''.join(':'+p+'/' for p in parts[3:-1]) + ':' + parts[-1]


def set_location(entry, path):
    p = Path(path); parts = p.parts; location = entry.find('LOCATION')
    location.set('DIR', '/' + ''.join(':'+s+'/' for s in parts[3:-1]) + ':')
    location.set('FILE', p.name); location.set('VOLUME', parts[2]); location.set('VOLUMEID', parts[2])


def merge_entry(existing, incoming, incoming_slots, memory_slots, offset_ms):
    result = copy.deepcopy(existing)
    occupied = {int(q.get('HOTCUE', '-1')) for q in result.findall('CUE_V2') if int(q.get('HOTCUE', '-1')) >= 0}
    for q in incoming.findall('CUE_V2'):
        slot = int(q.get('HOTCUE', '-1'))
        if q.get('TYPE') == '4' or slot not in set(incoming_slots) | set(memory_slots): continue
        addition = copy.deepcopy(q)
        if slot in memory_slots:
            addition.set('HOTCUE', '-1'); addition.set('NAME', f'Incoming hotcue {slot+1}')
        else:
            require(slot not in occupied, ('Merge would overwrite occupied hotcue', slot+1))
            occupied.add(slot)
        addition.set('START', str(float(q.get('START'))+offset_ms))
        result.append(addition)
    return result


def shift_source_marker(cue, offset_ms, bpm):
    """Keep measured beat phase when processing trims a few opening milliseconds."""
    import math
    start = float(cue.get('START')) + offset_ms
    note = None
    if start < 0:
        require(start >= -50, 'Large negative adjusted cue requires review')
        original = start
        if cue.get('TYPE') == '4':
            require(bpm > 0, 'Cannot shift a grid without positive BPM')
            bar = 240000 / bpm
            start += math.ceil(-start/bar)*bar
            action = 'use_next_equivalent_downbeat'
        else:
            require(cue.get('TYPE') == '0', 'Truncated loop/special cue requires review')
            start = 0.
            action = 'clamp_unavailable_opening_point_to_file_start'
        note = dict(type=cue.get('TYPE'), hotcue=cue.get('HOTCUE'), measured_start_ms=original, final_start_ms=start, action=action)
    cue.set('START', str(start))
    return note


def playlist_nml_filename(name):
    """Keep the playlist name readable while ensuring it is one safe filename."""
    cleaned = ''.join('_' if c in '/\\:' or ord(c) < 32 else c for c in name).strip().rstrip('.')
    require(cleaned and cleaned not in {'.', '..'} and not cleaned.startswith('.'), 'Playlist name cannot form a safe NML filename')
    require(len((cleaned + '.nml').encode('utf-8')) <= 255, 'Playlist name is too long for an NML filename')
    return cleaned + '.nml'


@with_job_waveform_scratch
def recheck_library_collision(track, target, collection, *, scratch):
    """Recover a filename match missed by an older or incomplete library index."""
    target = Path(target).resolve()
    saved = collection_index(collection).get(str(target),[])
    if len(saved)!=1:
        return None
    staged = Path(track['staged'])
    digest = sha(target)
    if sha(staged)!=track['prepared_sha256']:
        raise ValueError(f"The prepared file changed: {track['title']}")
    evidence = compare_paths(staged,target,scratch)
    if (not evidence.get('supported') or abs(evidence['offset_ms'])>100
            or min(w['correlation'] for w in evidence.get('checks',[]))<.99
            or audio_info(staged)['mik']!=audio_info(target)['mik']):
        return None
    if sha(target)!=digest:
        raise ValueError(f"The existing library file changed: {target.name}")
    return dict(path=str(target),sha256=digest,evidence=evidence,cue_comparisons=[],
                verified_filename_collision=True)


@with_job_waveform_scratch
def prepare_final(job, decisions, *, scratch):
    """Build a reviewable draft and immutable expected entries before library writes."""
    job = Path(job); m = load(job/'manifest.json'); audit = load(job/'audit.json'); decisions = load(decisions)
    require(not (job/'apply-completed.json').exists(), 'Job already applied')
    require(sha(audit['collection']) == audit['collection_sha256'], 'Collection changed since audit; refresh first')
    choice = {str(d['track_id']):d for d in decisions}
    require(len(choice) == len(decisions) == len(m['tracks']), 'Need one explicit decision for every source member')
    old = collection_index(job/'collection-before.nml'); root = base_nml(job); collection = root.find('COLLECTION'); playlist = root.find('.//PLAYLIST')
    target_names = {p.name.casefold() for p in Path(audit['library']).iterdir()}; finals = set(); plan = []; approved = []
    audit_rows = {str(r['track_id']):r for r in audit['rows']}
    for row, entry, reference in zip(m['tracks'], list(collection), list(playlist)):
        decision = choice[str(row['track_id'])]; action = decision.get('action'); policy = decision.get('metadata')
        require(action in {'add', 'reuse'}, ('Unresolved action', row['track_id']))
        require(action == 'reuse' or row.get('intake', {}).get('action') != 'reuse',
                ('Intake reuse cannot be copied or moved as a new track', row['track_id']))
        require(sha(row['staged']) == row['prepared_sha256'], ('Prepared file changed', row['staged']))
        selected_hash = None
        if action == 'add':
            require(policy == 'source', 'New file needs source metadata')
            filename = decision.get('filename') or row.get('final_basename') or Path(row['staged']).name
            require(Path(filename).name == filename, 'New filename must not include directories')
            final = Path(audit['library']) / filename
            require(not final.exists() and filename.casefold() not in target_names, ('Target collision', final))
        else:
            final = Path(decision['path']).resolve()
            candidates = [c for c in audit_rows[str(row['track_id'])]['candidates'] if c['path'] == str(final) and c['evidence']['supported']]
            require(len(candidates) == 1, ('Reuse lacks verified audio evidence', final))
            selected_hash = candidates[0]['sha256']; require(sha(final) == selected_hash, ('Reused file changed', final))
            require(decision.get('expected_sha256', selected_hash) == selected_hash,
                    ('Approved library copy changed; review again', final))
            require(policy in {'preserve', 'merge', 'source'}, ('Unresolved metadata policy', row['track_id']))
            if final.as_posix() in old:
                require(policy != 'source' or decision.get('replace_existing_metadata') is True, 'Replacing existing metadata needs an explicit decision')
        require(str(final).casefold() not in finals, 'Repeated final paths require explicit multi-reference support; not supported in v0.1')
        finals.add(str(final).casefold())
        offset = 0.; previous = None; boundary_adjustments = []
        if policy in {'preserve', 'merge'}:
            candidates = old.get(str(final), []); require(len(candidates) == 1, ('Ambiguous/missing collection entry', final))
            previous = candidates[0]; chosen = copy.deepcopy(previous)
        else: chosen = copy.deepcopy(entry)
        timing = None
        if policy != 'preserve':
            physical = row['staged'] if action == 'add' else str(final)
            compare = compare_processed_audio if action == 'add' else compare_paths
            timing = compare(row['source'], physical, scratch)
            if timing.get('offset_spread_ms', 999) > 2 or not timing.get('checks') or min(
                    check['correlation'] for check in timing['checks']) < .8:
                print(f"Timing evidence for {m['playlist_name']} track {row['order']}: {timing}", flush=True)
                raise ValueError(f"{m['playlist_name']} · Track {row['order']} · {row['title'].strip()}\n\n"
                                 "The importer could not align the beatgrid and cues with this audio file. "
                                 "Review the track before importing.")
            offset = timing['offset_ms']
            if policy == 'merge': chosen = merge_entry(previous, entry, decision.get('incoming_slots', []), decision.get('memory_slots', []), offset)
            else:
                for cue in chosen.findall('CUE_V2'):
                    adjustment = shift_source_marker(cue, offset, float(chosen.find('TEMPO').get('BPM')))
                    if adjustment: boundary_adjustments.append(adjustment)
        if decision.get('sync_mik_comment'):
            comment = audio_info(row['staged'] if action == 'add' else final)['mik']
            require(comment, 'Cannot synchronize a missing MIK comment'); chosen.find('INFO').set('COMMENT', comment)
        # Reused entries retain their original LOCATION and volume identifiers too.
        if policy == 'source': set_location(chosen, final)
        collection.remove(entry); collection.append(chosen); reference.find('PRIMARYKEY').set('KEY', file_key(final))
        plan.append(dict(track_id=row['track_id'], order=row['order'], title=row['title'], source=row['staged'], final=str(final), action=action, metadata=policy, source_sha256=row['prepared_sha256'], final_sha256=selected_hash, decision=decision, timing=timing, boundary_adjustments=boundary_adjustments, missing_mik_approved=row.get('missing_mik_approved', False)))
        approved.append(ET.tostring(chosen, encoding='unicode'))
    require(len(plan) == len(m['tracks']), 'Incomplete build')
    filename = playlist_nml_filename(m['playlist_name'])
    ET.indent(root); ET.ElementTree(root).write(job/filename, encoding='UTF-8', xml_declaration=True)
    m['playlist_nml'] = filename; write(job/'manifest.json', m)
    write(job/'consolidation-plan.json', plan); write(job/'approved-entries.json', approved); write(job/'decisions.json', decisions)
    write(job/'final-file-map.json', {r['original_filename']:p['final'] for r,p in zip(m['tracks'],plan)})
    verify_final(job, preflight=True)
    return plan


def verify_final(job, preflight=False, resumed_paths=()):
    job = Path(job); m = load(job/'manifest.json'); plan = load(job/'consolidation-plan.json'); approved = load(job/'approved-entries.json')
    filename = m.get('playlist_nml', 'playlist.nml')
    require(Path(filename).name == filename and filename.endswith('.nml'), 'Invalid playlist NML filename in manifest')
    root = ET.parse(job/filename).getroot(); entries = list(root.find('COLLECTION')); node = root.find('.//NODE[@TYPE="PLAYLIST"]'); playlist = node.find('PLAYLIST')
    require(node.get('NAME') == m['playlist_name'], 'Playlist name changed')
    require(len(entries) == len(playlist) == len(plan) == len(m['tracks']), 'Playlist count mismatch')
    require([e.find('PRIMARYKEY').get('KEY') for e in playlist] == [file_key(p['final']) for p in plan], 'Playlist sequence changed')
    old = collection_index(job/'collection-before.nml'); notes = []; rows = []; prepared_comment_provenance = []
    for row, p, e, expected in zip(m['tracks'], plan, entries, approved):
        require(row['track_id'] == p['track_id'], 'Track identity/order mismatch')
        require(entry_path(e) == p['final'], 'Playback path mismatch')
        require(entry_signature(e) == entry_signature(ET.fromstring(expected)), 'Approved metadata changed')
        path = p['source'] if preflight and p['action'] == 'add' and p['final'] not in resumed_paths else p['final']
        require(sha(path) == (p['source_sha256'] if p['action'] == 'add' else p['final_sha256']), ('Audio hash changed', path))
        if p['metadata'] == 'preserve':
            before = old[p['final']][0]; adjusted = copy.deepcopy(e)
            if p['decision'].get('sync_mik_comment'):
                if 'COMMENT' in before.find('INFO').attrib: adjusted.find('INFO').set('COMMENT', before.find('INFO').get('COMMENT'))
                else: adjusted.find('INFO').attrib.pop('COMMENT', None)
            require(entry_signature(adjusted) == entry_signature(before), 'Existing metadata unexpectedly changed')
        if p['metadata'] == 'merge':
            before = old[p['final']][0]
            require(entry_signature(e.find('TEMPO')) == entry_signature(before.find('TEMPO')), 'Merge changed existing tempo')
            actual = [entry_signature(q) for q in e.findall('CUE_V2')]
            require(all(entry_signature(q) in actual for q in before.findall('CUE_V2')), 'Merge lost existing markers/grid')
        info = audio_info(path); current_comment = e.find('INFO').get('COMMENT', '')
        if not info['mik']:
            # Reusing audio does not require retagging it. For a newly registered
            # entry, verified matching prepared audio supplies the analyzed MIK
            # comment already present in the source-derived NML entry.
            prepared_mik = audio_info(p['source'])['mik'] if p['metadata'] == 'source' and p['action'] == 'reuse' else ''
            if prepared_mik and current_comment == prepared_mik:
                require(sha(p['source']) == p['source_sha256'], 'Analyzed prepared copy changed')
                prepared_comment_provenance.append(dict(track_id=row['track_id'], title=row['title'], comment=prepared_mik, source=p['source'], reused_file=p['final']))
            else:
                require(p['missing_mik_approved'], ('Unapproved missing MIK', row['title']))
                notes.append(dict(track_id=row['track_id'], reason='Approved missing MIK', title=row['title']))
        elif info['mik'] != current_comment:
            notes.append(dict(track_id=row['track_id'], reason='Existing collection comment preserved; differs from embedded MIK', title=row['title']))
        for q in e.findall('CUE_V2'):
            require(float(q.get('START')) >= 0, 'Negative cue')
            if q.get('TYPE') == '5': require(float(q.get('LEN')) > 0, 'Invalid loop')
        rows.append(dict(order=row['order'], path=p['final'], cues=len(cue_rows(e))))
    result = dict(status='passed_with_disclosed_exceptions' if notes else 'passed', phase='preflight' if preflight else 'final', tracks=len(rows), order_matches=True, exceptions=notes, mik_comments_from_prepared_copies=prepared_comment_provenance, rows=rows)
    write(job/('preflight-verification.json' if preflight else 'final-verification.json'), result)
    return result


def apply_plan(job, move=False, *, progress=None):
    job = Path(job); m = load(job/'manifest.json'); audit = load(job/'audit.json'); plan = load(job/'consolidation-plan.json')
    require(not (job/'apply-completed.json').exists(), 'Already applied; verify existing output instead of repeating')
    require(sha(audit['collection']) == audit['collection_sha256'], 'Saved collection changed since approval')
    journal_path = job/'apply-journal.json'
    before_path = job/'library-before.json'
    if journal_path.exists():
        require(before_path.is_file(), 'Partial apply journal has no baseline; reconcile before resuming')
        before = load(before_path)
        completed = load(journal_path)
    else:
        before = {str(p):sha(p) for p in Path(audit['library']).rglob('*') if p.is_file() and p.suffix.lower() in AUDIO}
        write(before_path, before)
        completed = []
    adds = {r['final']:r for r in plan if r['action'] == 'add'}
    recorded = {r['final']:r for r in completed}
    require(len(recorded) == len(completed) and set(recorded) <= set(adds), 'Apply journal does not match plan')
    for final, record in recorded.items():
        require(record['source'] == adds[final]['source'] and record.get('mode', 'move' if move else 'copy') == ('move' if move else 'copy'),
                ('Resume mode or source differs from journal', final))
    resumed = set()
    for final, row in adds.items():
        target = Path(final)
        if target.exists():
            require(final in recorded and sha(target) == row['source_sha256'], ('Unowned or differing destination', target))
            resumed.add(final)
        require(final not in before, ('Destination was part of original library', final))
    verify_final(job, preflight=True, resumed_paths=resumed)
    for number,(final,row) in enumerate(adds.items(),1):
        if final in resumed:
            continue
        if progress:
            progress(number,row)
        if final not in recorded:
            record = dict(track_id=row['track_id'], status='copy_started', source=row['source'],
                          final=final, mode='move' if move else 'copy')
            completed.append(record)
            recorded[final] = record
            write(journal_path, completed)
        with tempfile.TemporaryDirectory(prefix='.dj-apply-', dir=Path(final).parent) as scratch:
            temporary = Path(scratch)/'audio'
            copy_exclusive(row['source'], temporary, row['source_sha256'])
            os.link(temporary, final)
        require(sha(final) == row['source_sha256'], ('Published copy hash mismatch', final))
        recorded[final]['status'] = 'copy_verified'
        write(journal_path, completed)
    for p, digest in before.items():
        require(sha(p) == digest, ('Pre-existing library audio changed', p))
    require(sha(audit['collection']) == audit['collection_sha256'], 'Saved collection changed during apply')
    result = verify_final(job)
    if move:
        for final, row in adds.items():
            source = Path(row['source'])
            if source.exists():
                require(sha(source) == row['source_sha256'], ('Source changed before move unlink', source))
                source.unlink()
            recorded[final]['status'] = 'move_verified'
            write(journal_path, completed)
    completion = dict(status='ready_for_manual_traktor_import', copied_or_moved_new=sum(p['action']=='add' for p in plan), reused=sum(p['action']=='reuse' for p in plan), mode='move' if move else 'copy', existing_audio_unchanged=len(before), collection_unchanged=True, validation=result['status'])
    write(job/'apply-completed.json', completion); m['status'] = completion['status']; write(job/'manifest.json', m)
    return completion


def main():
    p = argparse.ArgumentParser(description=__doc__); sub = p.add_subparsers(dest='command', required=True)
    s = sub.add_parser('stage'); s.add_argument('--source', required=True); s.add_argument('--job', required=True); s.add_argument('--playlist'); s.add_argument('--preserve-order-numbers', action='store_true')
    s.add_argument('--filename-map', help='JSON object mapping reviewed Pioneer track IDs to explicit staging basenames')
    s.add_argument('--library', help='Audit this music library first and stage only unmatched recordings')
    s.add_argument('--collection', help='Optional saved collection for preferring registered duplicates')
    s.add_argument('--process-track-id', action='append', default=[], help='Explicitly approved intake exception')
    s = sub.add_parser('intake-report'); s.add_argument('--manifest', required=True); s.add_argument('--job', required=True)
    s.add_argument('--library', required=True); s.add_argument('--collection')
    s = sub.add_parser('adopt-folder'); s.add_argument('--folder', required=True); s.add_argument('--job', required=True)
    s = sub.add_parser('pn-plan'); s.add_argument('--job', required=True); s.add_argument('--allow-original', action='append', default=[]); s.add_argument('--pn-only', action='store_true'); s.add_argument('--allow-missing-mik', action='append', default=[])
    s = sub.add_parser('promote'); s.add_argument('--job', required=True)
    s = sub.add_parser('cleanup'); s.add_argument('--job', required=True); s.add_argument('--preserve-order-numbers', action='store_true')
    s = sub.add_parser('audit'); s.add_argument('--job', required=True); s.add_argument('--library', default=str(DEFAULT_LIBRARY)); s.add_argument('--collection', required=True); s.add_argument('--index')
    s = sub.add_parser('prepare-final'); s.add_argument('--job', required=True); s.add_argument('--decisions', required=True)
    s = sub.add_parser('apply'); s.add_argument('--job', required=True); s.add_argument('--move', action='store_true')
    s = sub.add_parser('verify'); s.add_argument('--job', required=True)
    a = p.parse_args()
    if a.command == 'stage': result = stage(a.source, a.job, a.playlist, a.preserve_order_numbers, filename_map=a.filename_map,
                                            library=a.library, collection=a.collection, process_ids=a.process_track_id)
    elif a.command == 'intake-report':
        result = intake_delta(load(a.manifest)['tracks'], a.library, a.job, a.collection)
    elif a.command == 'adopt-folder': result = adopt_folder(a.folder, a.job)
    elif a.command == 'pn-plan': result = finish_plan(a.job, a.allow_original, a.pn_only, a.allow_missing_mik)
    elif a.command == 'promote': result = promote(a.job)
    elif a.command == 'cleanup': result = clean_prepared(a.job, a.preserve_order_numbers)
    elif a.command == 'audit': result = audit_library(a.job, a.library, a.collection, a.index)
    elif a.command == 'prepare-final': result = prepare_final(a.job, a.decisions)
    elif a.command == 'apply': result = apply_plan(a.job, a.move)
    else: result = verify_final(a.job)
    if isinstance(result, dict): print(json.dumps({k:v for k,v in result.items() if k not in {'tracks', 'rows'}}, indent=2))
    else: print('Prepared', len(result), 'explicit track decisions')


if __name__ == '__main__':
    main()
