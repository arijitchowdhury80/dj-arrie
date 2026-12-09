#!/usr/bin/env python3
"""Export Static Look storage order and master intensity for the three audited snapshots."""

import argparse
import csv
from pathlib import Path
import re
import struct
import sys


def read_looks(data, first_name):
    label = (first_name + "\0").encode("utf-16-le")
    header = struct.pack("<III", 5, 1, len(label) // 2)
    start = data.index(header + label)
    marker = struct.pack("<II", 5, 1)
    for match in re.compile(re.escape(marker)).finditer(data, start):
        length = struct.unpack_from("<I", data, match.end())[0]
        if not 1 <= length <= 150:
            continue
        offset = match.end() + 4
        end = offset + length * 2
        name = data[offset:end].decode("utf-16-le", errors="replace")
        if not name.endswith("\0") or (name[:-1] and not name[:-1].isprintable()):
            continue
        count = struct.unpack_from("<I", data, end)[0]
        intensities = list(struct.iter_unpack("<Id", data[end + 4:end + 4 + count * 12]))
        if len(intensities) != count or any(not 0 <= value <= 1 for _, value in intensities):
            raise ValueError(f"unexpected master intensity table at byte {end}")
        yield offset, name[:-1], intensities


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=("arrie", "diamond", "big-rig"))
    parser.add_argument("venue", type=Path)
    args = parser.parse_args()
    first_name, expected = {
        "arrie": ("Walls · Champagne", 128),
        "diamond": ("Static Ice White", 128),
        "big-rig": ("Static - Amber White", 32),
    }[args.project]
    try:
        looks = list(read_looks(args.venue.read_bytes(), first_name))
        if len(looks) != expected:
            raise ValueError(f"expected {expected} records, found {len(looks)}")
    except (OSError, struct.error, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("storage_order", "name", "name_byte_offset", "master_intensity_by_internal_id"))
    for order, (offset, name, intensities) in enumerate(looks, 1):
        values = " ".join(f"{fixture}={intensity:.6g}" for fixture, intensity in intensities)
        writer.writerow((order, name, offset, values))


if __name__ == "__main__":
    main()
