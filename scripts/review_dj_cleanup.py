#!/usr/bin/env python3
"""Inventory project job artifacts and optionally archive reviewed duplicate ZIPs."""

import argparse
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import unquote
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

PROJECT = Path(__file__).resolve().parents[1]
JOB_ROOTS = ("output", "outputs")
AUDIO_SUFFIXES = {".aac", ".aif", ".aiff", ".flac", ".m4a", ".mp3", ".ogg", ".wav"}
OPEN_STATES = {
    "staging_planned", "awaiting_manual_pn_mik", "awaiting_manual_mik",
    "ready_for_duplicate_audit", "awaiting_user_conflict_decisions",
    "awaiting_intake_review", "ready_for_manual_traktor_import",
}
# Job ZIPs have a known provenance. Other ZIPs may be project backups.
ZIP_PREFIX = "wetransfer_"
REFERENCE_SUFFIXES = {".nml", ".m3u", ".m3u8", ".pls", ".tsi"}
MUSIC_ROOT = PROJECT.parents[2] / "Music"


def items(folder):
    for base, dirs, files in os.walk(folder, followlinks=False):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (Path(base) / d).is_symlink()]
        for name in files:
            path = Path(base) / name
            if not path.is_symlink() and path.is_file():
                yield path


def file_digest(path):
    with path.open("rb") as handle:
        digest = sha256()
        for block in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def project_relative(path):
    return str(path.relative_to(PROJECT))


def artifact_type(path, parts):
    folders = {part.casefold() for part in parts[:-1]}
    if any("backup" in part for part in folders):
        return "backups"
    if path.suffix.casefold() == ".zip":
        return "archives"
    if "songs-list" in folders:
        return "staged_audio"
    if path.suffix.casefold() in AUDIO_SUFFIXES:
        return "other_audio"
    if path.suffix.casefold() == ".nml":
        return "traktor_files"
    if "pioneer" in folders:
        return "pioneer_metadata"
    return "other"


def inspect():
    jobs = defaultdict(lambda: {"bytes": 0, "files": 0, "open_manifests": [], "bytes_by_type": defaultdict(int)})
    files = defaultdict(list)
    protected = set()
    issues = []
    for root_name in JOB_ROOTS:
        folder = PROJECT / root_name
        if not folder.is_dir() or folder.is_symlink():
            continue
        for path in items(folder):
            try:
                size = path.stat().st_size
            except OSError as error:
                issues.append({"path": project_relative(path), "error": str(error)})
                continue
            relative = path.relative_to(folder)
            job = jobs[str(Path(root_name) / relative.parts[0])]
            job["bytes"] += size
            job["files"] += 1
            job["bytes_by_type"][artifact_type(path, relative.parts)] += size
            if path.suffix.casefold() == ".zip" and path.name.casefold().startswith(ZIP_PREFIX):
                files[size].append(path)
            if path.name != "manifest.json":
                continue
            try:
                data = json.loads(path.read_text())
            except (OSError, ValueError) as error:
                issues.append({"path": project_relative(path), "error": str(error)})
                continue
            if not isinstance(data, dict) or data.get("status") not in OPEN_STATES:
                continue
            if data.get("superseded_by"):
                continue
            job["open_manifests"].append({"path": project_relative(path), "status": data["status"]})
            for field in ("source_input", "staging_folder", "source_export", "source_manifest"):
                if isinstance(data.get(field), str) and data[field]:
                    value = Path(data[field]).expanduser()
                    if value.is_absolute():
                        protected.add(value.resolve())

    duplicate_groups = []
    for size, matches in files.items():
        if len(matches) < 2 or size == 0:
            continue
        by_digest = defaultdict(list)
        for path in matches:
            try:
                by_digest[file_digest(path)].append(path)
            except OSError as error:
                issues.append({"path": project_relative(path), "error": str(error)})
        for digest, paths in by_digest.items():
            if len(paths) < 2:
                continue
            keep = min(paths, key=lambda p: (not any(p == a or a in p.parents for a in protected), str(p)))
            duplicate_groups.append({
                "sha256": digest,
                "bytes_per_copy": size,
                "keep": project_relative(keep),
                "reviewable_copies": [
                    project_relative(p) for p in paths if p != keep
                    and not any(p == a or a in p.parents for a in protected)
                ],
                "protected_additional_copies": [
                    project_relative(p) for p in paths if p != keep
                    and any(p == a or a in p.parents for a in protected)
                ],
            })
    return {
        "jobs": [{"path": p, **v} for p, v in sorted(jobs.items(), key=lambda item: -item[1]["bytes"])],
        "duplicate_job_zips": duplicate_groups,
        "read_errors": issues,
        "protected_paths": sorted(map(str, protected)),
    }


def review_paths(report, paths, keep_zip, source_manifest):
    candidates = {}
    for supplied in paths:
        rel = Path(supplied)
        path = PROJECT / rel
        if (rel.is_absolute() or ".." in rel.parts or not rel.parts or rel.parts[0] not in JOB_ROOTS
                or len(rel.parts) < 2 or path.resolve() != path or not path.exists()):
            raise SystemExit(f"Expected an existing project output path without symlinks: {supplied}")
        candidates[path] = {
            "bytes": sum(p.stat().st_size for p in items(path)) if path.is_dir() else path.stat().st_size,
            "references": [],
            "protected_by": [raw for raw in report["protected_paths"]
                             if Path(raw) == path or Path(raw) in path.parents or path in Path(raw).parents],
            "verified_recovery": None,
        }

    retained_digest = file_digest(keep_zip) if keep_zip else None
    source_rows = json.loads(source_manifest.read_text())["tracks"] if source_manifest else []
    expected = {Path(row["staged"]).name: row for row in source_rows if row.get("staged")}
    for path, review in candidates.items():
        if path.is_file() and path.suffix.lower() == ".zip" and keep_zip:
            if path != keep_zip and path.stat().st_size == keep_zip.stat().st_size and file_digest(path) == retained_digest:
                review["verified_recovery"] = str(keep_zip)
        if path.is_dir() and expected:
            children = {p.name: p for p in path.iterdir()}
            if children.keys() == expected.keys() and all(
                file.is_file() and not file.is_symlink()
                and file_digest(file) == expected[name]["source_sha256"]
                and file_digest(Path(expected[name]["source"])) == expected[name]["source_sha256"]
                for name, file in children.items()
            ):
                review["verified_recovery"] = str(source_manifest)

    roots = (MUSIC_ROOT / "Traktor", MUSIC_ROOT / "Playlist",
             Path.home() / "Documents/Native Instruments", *(PROJECT / n for n in JOB_ROOTS))
    checked = 0
    patterns = {}
    names = tuple(path.name.lower().encode() for path in candidates)
    for path in candidates:
        # Traktor represents the same path as /:folder/:child in NML.
        relative = PROJECT.name + "/" + project_relative(path)
        forms = (relative, relative.replace("/", "/:"), relative.replace("/", ":"))
        patterns[path] = re.compile(
            rb"(?:" + b"|".join(re.escape(form.encode()) for form in forms) + rb")(?=[/:\"'<\r\n]|$)",
            re.IGNORECASE,
        )
    for root in roots:
        if not root.is_dir():
            raise SystemExit(f"Reference folder is unavailable: {root}")
        for file in items(root):
            if file.suffix.lower() not in REFERENCE_SUFFIXES:
                continue
            data = file.read_bytes()
            checked += 1
            lowered = data.lower()
            if PROJECT.name.lower().encode() not in lowered:
                continue
            if b"%" in data:
                data = unquote(data.decode("utf-8", errors="replace")).encode()
                lowered = data.lower()
            if not any(name in lowered for name in names):
                continue
            for path, pattern in patterns.items():
                if pattern.search(data):
                    candidates[path]["references"].append(str(file))
    return candidates, checked


def trash_verified(candidates):
    if any(info["references"] or info["protected_by"] or not info["verified_recovery"]
           for info in candidates.values()):
        raise SystemExit("Trash refused. Each target needs verified recovery, zero references and zero active dependencies.")
    if sys.platform != "darwin":
        raise SystemExit("Moving reviewed paths to Trash requires macOS.")
    destinations = {}
    for path in candidates:
        volume = next(parent for parent in path.parents if os.path.ismount(parent))
        trash = Path.home() / ".Trash" if volume == Path("/") else volume / ".Trashes" / str(os.getuid())
        if (not trash.is_dir() or trash.is_symlink() or trash.stat().st_uid != os.getuid()
                or trash.stat().st_dev != path.stat().st_dev or not os.access(trash, os.W_OK)):
            raise SystemExit(f"Writable Trash on the same volume is unavailable: {trash}")
        destinations[path] = trash / f"{path.stem} [DJ-aRRIe {uuid4().hex[:8]}]{path.suffix}"
    for path, destination in destinations.items():
        if os.path.lexists(destination) or path.resolve(strict=True) != path:
            raise SystemExit(f"Cleanup path changed during review: {path}")
        path.rename(destination)
        print(f"Moved to Trash: {project_relative(path)} → {destination.name}", flush=True)


def archive_copy(report, selected):
    # Recompute current evidence on every call. The saved report is a review artifact.
    choices = {
        rel: group for group in report["duplicate_job_zips"]
        for rel in group["reviewable_copies"]
    }
    if selected not in choices or report["read_errors"]:
        raise SystemExit("Only currently verified, unprotected duplicate job ZIPs with a clean scan can be archived.")
    group = choices[selected]
    source, keep = PROJECT / selected, PROJECT / group["keep"]
    archive_root = PROJECT / ".cleanup-archive"
    if archive_root.is_symlink():
        raise SystemExit(f"Archive root must not be a symlink: {archive_root}")
    for path in (source, keep):
        if path.resolve() != path or not path.is_file() or file_digest(path) != group["sha256"]:
            raise SystemExit(f"Archive copy changed during review: {path}")
    archive = archive_root / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    archive.mkdir(parents=True, exist_ok=False)
    target = archive / source.name
    journal = archive / "backup.json"
    journal.write_text(json.dumps({
        "original": str(source), "archived": str(target), "retained_copy": str(keep),
        "sha256": group["sha256"],
    }, indent=2) + "\n")
    # Destination was just created exclusively, backup record exists before the move.
    source.rename(target)
    if file_digest(target) != group["sha256"]:
        raise SystemExit(f"Readback mismatch. Review the recovery record at {journal}.")
    print(f"Archived {source} → {target}")
    print(f"Restore using the paths in {journal}.")


CACHE_NAMES = {"audio-cache", "intake-audio-cache"}
WAVEFORM_NAME = re.compile(r"[0-9a-f]{64}(?:-expanded|-legacy)?[.]npz")
WAVEFORM_MEMBERS = {"windows.npy", "starts.npy", "envelope.npy", "samples.npy", "mono_hash.npy"}


def waveforms_in_job(job):
    """Return only recognized, regenerable waveform files under one inactive job."""
    relative = Path(job)
    folder = PROJECT / relative
    if (len(relative.parts) != 2 or relative.parts[0] not in JOB_ROOTS
            or folder.resolve() != folder or not folder.is_dir()):
        raise SystemExit("Provide one real project job, for example output/my-job.")
    for manifest in folder.rglob("manifest.json"):
        if manifest.is_symlink() or manifest.resolve() != manifest:
            raise SystemExit(f"Inspect the linked manifest before cleanup: {manifest}")
        try:
            summary = json.loads(manifest.read_text())
        except (OSError, ValueError) as error:
            raise SystemExit(f"Cannot verify the job manifest: {manifest}: {error}")
        if isinstance(summary, dict) and summary.get("status") in OPEN_STATES and not summary.get("superseded_by"):
            raise SystemExit(f"Job still active: {manifest}")
    rows = []
    for name in sorted(CACHE_NAMES):
        cache = folder / name
        if not cache.exists() and not cache.is_symlink():
            continue
        if cache.resolve() != cache or not cache.is_dir():
            raise SystemExit(f"Unsafe waveform cache path: {cache}")
        for file in sorted(cache.iterdir()):
            if not WAVEFORM_NAME.fullmatch(file.name) or file.is_symlink() or not file.is_file():
                continue
            try:
                with ZipFile(file) as archive:
                    members = set(archive.namelist())
                    if not (WAVEFORM_MEMBERS - {"starts.npy"} <= members <= WAVEFORM_MEMBERS):
                        continue
            except (BadZipFile, OSError):
                continue
            stat = file.stat()
            rows.append({"path": project_relative(file), "bytes": stat.st_size,
                         "modified_ns": stat.st_mtime_ns, "sha256": file_digest(file)})
    return {"kind": "regenerable_job_waveforms", "job": project_relative(folder), "files": rows}


def purge_waveform_plan(plan_path):
    approved = json.loads(plan_path.read_text())
    if not isinstance(approved, dict) or approved.get("kind") != "regenerable_job_waveforms":
        raise SystemExit("Provide a waveform plan written by --plan-waveforms.")
    current = waveforms_in_job(approved["job"])
    if current != approved:
        raise SystemExit("The waveform cache changed since review. Make a new plan.")
    for row in approved["files"]:
        file = PROJECT / row["path"]
        if file.resolve() != file or file_digest(file) != row["sha256"]:
            raise SystemExit(f"Cache file changed during cleanup: {file}")
        file.unlink()
    return sum(row["bytes"] for row in approved["files"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--archive-copy", metavar="PROJECT_RELATIVE_ZIP",
                         help="Archive one explicitly reviewed duplicate ZIP inside the project")
    actions.add_argument("--save-report", action="store_true",
                         help="Save a dated JSON inventory in addition to the terminal summary")
    actions.add_argument("--review-path", action="append", metavar="PROJECT_RELATIVE_PATH",
                         help="Review an exact output file or folder against saved Traktor and active job paths")
    actions.add_argument("--plan-waveforms", metavar="PROJECT_RELATIVE_JOB",
                         help="List regenerable waveform files for one inactive job")
    actions.add_argument("--purge-waveforms", type=Path, metavar="REVIEWED_PLAN",
                         help="Remove only the verified waveform files in a reviewed plan")
    parser.add_argument("--plan-output", type=Path, metavar="FILE",
                        help="Write --plan-waveforms results to this new file")
    parser.add_argument("--keep-zip", type=lambda p: Path(p).expanduser().resolve(strict=True),
                        help="Verify selected ZIPs against this retained original")
    parser.add_argument("--source-manifest", type=lambda p: Path(p).expanduser().resolve(strict=True),
                        help="Compare selected staged audio with the manifest and original audio")
    parser.add_argument("--trash-reviewed", action="store_true",
                        help="Move the exact reviewed paths to Finder Trash after successful checks")
    args = parser.parse_args()
    if not args.review_path and (args.keep_zip or args.source_manifest or args.trash_reviewed):
        parser.error("these options require --review-path")
    if args.plan_output and not args.plan_waveforms:
        parser.error("--plan-output requires --plan-waveforms")
    if args.plan_waveforms:
        result = waveforms_in_job(args.plan_waveforms)
        if args.plan_output:
            with args.plan_output.open("x") as stream:
                json.dump(result, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
        else:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        size = sum(row["bytes"] for row in result["files"])
        print(f"{len(result['files'])} regenerable waveform files, {size / 1024**2:.1f} MiB", file=sys.stderr)
        return
    if args.purge_waveforms:
        print(f"Purged {purge_waveform_plan(args.purge_waveforms) / 1024**2:.1f} MiB of regenerable waveforms")
        return
    report = inspect()
    if args.archive_copy:
        archive_copy(report, args.archive_copy)
        return
    if args.review_path:
        candidates, checked = review_paths(report, args.review_path, args.keep_zip, args.source_manifest)
        print(f"Checked {checked} saved collection, playlist and settings files.", flush=True)
        for path, info in candidates.items():
            print(f"{project_relative(path)}: {info['bytes'] / 1024**3:.2f} GiB", flush=True)
            print(json.dumps({k: v for k, v in info.items() if k != "bytes"}, indent=2), flush=True)
        if args.trash_reviewed:
            if report["read_errors"]:
                raise SystemExit("Trash refused because the project inventory had read errors.")
            trash_verified(candidates)
        return
    total = sum(job["bytes"] for job in report["jobs"])
    print(f"{len(report['jobs'])} job folders or loose files, {total / 1024**3:.2f} GiB total")
    for job in report["jobs"][:8]:
        active = " (active manifest)" if job["open_manifests"] else ""
        print(f"{job['bytes'] / 1024**3:6.2f} GiB  {job['path']}{active}")
    for group in report["duplicate_job_zips"]:
        print(f"Keep {group['keep']}")
        for copy in group["reviewable_copies"]:
            print(f"Review duplicate copy: {copy} ({group['bytes_per_copy'] / 1024**3:.2f} GiB)")
    print(f"{len(report['read_errors'])} scan errors")
    if args.save_report:
        destination = PROJECT / "output/cleanup-review"
        if destination.resolve() != destination:
            raise SystemExit(f"Report path must remain inside project: {destination}")
        destination.mkdir(parents=True, exist_ok=True)
        path = destination / f"inventory-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.json"
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        print(path)


if __name__ == "__main__":
    main()
