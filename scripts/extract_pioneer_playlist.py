"""Read-only Pioneer export extraction. Run with pyrekordbox installed.

Usage: python extract_pioneer_playlist.py SOURCE OUTPUT
Outputs original database records, ordered playlists, extended cues and grids.
Never modifies the export or audio. Retains legacy cue records for comparison.
"""
import sys, json, hashlib
from pathlib import Path
from dataclasses import asdict
sys.path.insert(0, str(Path(__file__).parent / 'vendor'))
from rekordbox_pdb import Database
from pyrekordbox.anlz import AnlzFile

def plain(value):
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items() if not str(k).startswith('_')}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, bytes):
        return {'hex': value.hex()}
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)

def extract(source, output):
    source, output = Path(source).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    db = Database.from_file(source / 'PIONEER/rekordbox/export.pdb')
    tracks = {}
    for t in db.tracks:
        audio = source / t.file_path.lstrip('/')
        assert audio.is_relative_to(source) and audio.is_file(), audio
        record = asdict(t)
        record.update(filename=t.filename, title=t.title, file_path=t.file_path,
                      analyze_path=t.analyze_path, source_sha256=hashlib.sha256(audio.read_bytes()).hexdigest())
        analysis = {}
        for suffix in ['.DAT', '.EXT', '.2EX']:
            ap = (source / t.analyze_path.lstrip('/')).with_suffix(suffix)
            if not ap.exists():
                continue
            parsed = AnlzFile.parse_file(ap)
            analysis[suffix] = {'sha256': hashlib.sha256(ap.read_bytes()).hexdigest(),
                'tag_types': parsed.tag_types,
                'records': [{'tag': tag.type, 'content': plain(tag.content)}
                            for tag in parsed.tags if tag.type in ['PCOB', 'PCO2', 'PQTZ', 'PQT2', 'PPTH']]}
        record['analysis'] = analysis
        extended = [r for r in analysis.get('.EXT', {}).get('records', []) if r['tag'] == 'PCO2']
        legacy = [r for r in analysis.get('.DAT', {}).get('records', []) if r['tag'] == 'PCOB']
        record['cue_source'] = 'EXT/PCO2' if extended else 'DAT/PCOB'
        record['cues'] = [dict(q, bank=r['content'].get('type', r['content'].get('cue_type')))
                          for r in (extended or legacy) for q in r['content']['entries']]
        for q in record['cues']:
            assert q['time'] >= 0
            if q['type'] == 2:
                assert q['loop_time'] > q['time']
        tracks[t.id] = record
    playlists = []
    for node in db.playlist_tree:
        record = asdict(node)
        entries = sorted([e for e in db.playlist_entries if e.playlist_id == node.id], key=lambda e: e.entry_index)
        record['entries'] = [asdict(e) for e in entries]
        assert all(e.track_id in tracks for e in entries)
        playlists.append(record)
    result = {'source': str(source), 'playlists': playlists, 'tracks': tracks,
              'lookups': {name: [asdict(x) for x in getattr(db, name)] for name in ['artists','albums','genres','keys','labels','colors']}}
    (output / 'extracted-playlists.json').write_text(json.dumps(result, indent=2, ensure_ascii=False))
    lines = []
    for playlist in playlists:
        lines.append(playlist['name'])
        for entry in playlist['entries']:
            t = tracks[entry['track_id']]
            lines.append(f"{entry['entry_index']:02d}. {t['title']} | {t['filename']}")
            for q in sorted(t['cues'], key=lambda q: (q['hot_cue'], q['time'])):
                kind = 'LOOP' if q['type'] == 2 else 'CUE'
                end = f" -> {q['loop_time']/1000:.3f}s" if kind == 'LOOP' else ''
                lines.append(f"    {kind} slot={q['hot_cue']} {q['time']/1000:.3f}s{end} {q.get('comment','')}")
    (output / 'playlist-and-cues.txt').write_text('\n'.join(lines)+'\n')
    summary = dict(tracks=len(tracks), playlists=len([p for p in playlists if not p['is_folder']]),
                   markers=sum(len(t['cues']) for t in tracks.values()),
                   loops=sum(q['type']==2 for t in tracks.values() for q in t['cues']),
                   hot_markers=sum(q['hot_cue']>0 for t in tracks.values() for q in t['cues']),
                   memory_markers=sum(q['hot_cue']==0 for t in tracks.values() for q in t['cues']))
    (output / 'extraction-summary.json').write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary))

if __name__ == '__main__':
    extract(*sys.argv[1:])
