#!/usr/bin/env python3
"""Identify a saved SoundSwitch project and verify its assigned Autoloop files."""

import argparse
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import struct
import uuid

from audit_projects import patch_rows, read_physical_patch
from read_autoloops import export


def check(project):
    header = json.loads((project / ".ssproj").read_text(encoding="utf-8"))
    venue = (project / "SoundSwitchVenues.bin").read_bytes()
    fixtures, _ = read_physical_patch(venue)
    buffer = io.StringIO()
    export(project, buffer)
    pads = list(csv.DictReader(io.StringIO(buffer.getvalue())))
    issues = []
    for row in pads:
        timeline = project / row["timeline_file"]
        label = f"Bank {row['bank']} pad {row['pad']} ({row['name']})"
        if not timeline.is_file():
            issues.append(f"{label}: missing {timeline.name}")
            continue
        with timeline.open("rb") as stream:
            prefix = stream.read(44)
        if prefix[:4] != bytes.fromhex("aaaa0955") or len(prefix) != 44:
            issues.append(f"{label}: unrecognized timeline header")
        elif prefix[28:44] != venue[28:44]:
            issues.append(f"{label}: first timeline venue differs from this project")
    patch = list(patch_rows(fixtures))
    for fixture in patch:
        del fixture["fixture_ids"]
    return {
        "project_path": str(project.resolve()),
        "project_id": header["id"],
        "sound_switch_project_version": header["version"],
        "first_venue_id": str(uuid.UUID(bytes_le=venue[28:44])),
        "venue_file_sha256": hashlib.sha256(venue).hexdigest(),
        "autoloop_pads_by_bank": dict(Counter(row["bank"] for row in pads)),
        "patch": patch,
        "autoloop_pads": pads,
        "issues": issues,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="path to an extracted SoundSwitch .ssproj directory")
    args = parser.parse_args()
    try:
        result = check(args.project)
    except (KeyError, OSError, ValueError, struct.error, IndexError) as exc:
        parser.exit(1, f"Could not read this project: {exc}\n")
    print(json.dumps(result, indent=2))
    return 1 if result["issues"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
