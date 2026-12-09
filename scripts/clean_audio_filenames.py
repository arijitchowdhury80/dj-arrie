"""Plan or apply direct-folder audio renames; preserve bytes and playlist mapping."""
import argparse
import hashlib
import json
import re
from pathlib import Path


def clean_stem(stem):
    stem = re.sub(r'_PN$', '', stem, flags=re.I)
    # Confirmed sorting/download codes, matched case-sensitively. Do not strip
    # arbitrary initials: AP Dhillon, DJ names and unknown codes retain identity.
    stem = re.sub(r'^(?:ad|ai|ak|aw|ax|az|bc|bt|bv|bw|bz|cb|cc|cg|ck|cm)-', '', stem)
    stem = re.sub(r'^(?:1[0-2]|[1-9])[AB]-\d{2,3}-', '', stem)
    stem = re.sub(r'^\d+(?:\s*[.\-]\s*|\s+)(?=\S)', '', stem)
    stem = re.sub(r'(?:-\d+)+$', '', stem)
    stem = re.sub(r'[,.]+', ' ', stem)
    return re.sub(r'\s+', ' ', stem).strip()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--report', required=True, type=Path)
    parser.add_argument('--file-map', type=Path)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--exclude-name', action='append', default=[])
    args = parser.parse_args()
    assert not args.report.exists(), 'Use a new report filename'
    plan = []
    targets = set()
    for path in sorted(args.folder.iterdir()):
        if path.name in args.exclude_name:
            continue
        if path.suffix.lower() not in {'.mp3', '.m4a', '.wav', '.flac', '.aif', '.aiff', '.aac', '.ogg'}:
            continue
        assert path.is_file() and not path.is_symlink(), path
        stem = clean_stem(path.stem)
        assert stem, path
        target = path.with_name(stem + path.suffix)
        assert target.name.casefold() not in targets, ('Filename collision', target)
        targets.add(target.name.casefold())
        if target != path:
            assert not target.exists(), ('Existing destination', target)
            plan.append(dict(old=str(path), new=str(target), sha256=digest(path)))
    mapping = json.loads(args.file_map.read_text()) if args.file_map else None
    report = dict(status='planned', renames=plan, completed=[])
    args.report.write_text(json.dumps(report, indent=2))
    if args.apply:
        for row in plan:
            source, target = Path(row['old']), Path(row['new'])
            assert not target.exists() and digest(source) == row['sha256']
            source.rename(target)
            assert digest(target) == row['sha256']
            if mapping is not None:
                mapping = {k: row['new'] if v == row['old'] else v for k, v in mapping.items()}
                args.file_map.write_text(json.dumps(mapping, indent=2))
            report['completed'].append(row)
            args.report.write_text(json.dumps(report, indent=2))
        report['status'] = 'completed'
        args.report.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
