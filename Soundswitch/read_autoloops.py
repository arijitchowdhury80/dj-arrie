#!/usr/bin/env python3
"""Export the ordered Autoloop bank maps from the audited SoundSwitch projects."""

import argparse
import csv
from pathlib import Path
import struct
import sys


class BankFile:
    def __init__(self, path):
        self.path = path
        self.data = path.read_bytes()
        self.offset = 0

    def take(self, size):
        value = self.data[self.offset:self.offset + size]
        if len(value) != size:
            raise ValueError(f"truncated record in {self.path} at byte {self.offset}")
        self.offset += size
        return value

    def number(self):
        return struct.unpack("<I", self.take(4))[0]

    def expect(self, value):
        actual = self.number()
        if actual != value:
            raise ValueError(f"unexpected value {actual} at byte {self.offset - 4} in {self.path}")

    def label(self):
        self.expect(1)
        content = self.take(2 * self.number()).decode("utf-16-le")
        if not content.endswith("\0"):
            raise ValueError(f"unterminated label in {self.path}")
        return content[:-1]

    def read(self, layout):
        if self.take(4) != bytes.fromhex("aaaa0955"):
            raise ValueError(f"unrecognized header in {self.path}")
        for value in (3, 0, 0, layout, 4):
            self.expect(value)
        names = [self.label() for _ in range(4)]
        count = self.number()
        loops = {}
        for _ in range(count):
            self.expect(2)
            loop_id = self.number()
            if loop_id in loops:
                raise ValueError(f"duplicate Autoloop ID {loop_id} in {self.path}")
            bars = self.number()
            name = self.label()
            legacy_bank = self.number()
            loops[loop_id] = (name, bars, legacy_bank)

        banks = []
        for _ in names:
            size = self.number()
            if size > 32:
                raise ValueError(f"unsupported bank size {size} in {self.path}")
            banks.append([self.number() for _ in range(size)])
            self.take(1)  # Bank flag. Its behavior has not been established.
        if self.offset != len(self.data):
            raise ValueError(f"unexpected bytes after bank map in {self.path}")
        return names, loops, banks


def export(project, output):
    legacy = BankFile(project / "SoundSwitchAutoLoops.bin")
    names, loops, banks = legacy.read(layout=2)
    for bank_index, bank in enumerate(banks):
        if any(loops[loop_id][2] != bank_index for loop_id in bank):
            raise ValueError(f"bank assignment disagrees with legacy record in {legacy.path}")

    extended = project / "SoundSwitchAutoLoopsEx.bin"
    if extended.exists():
        names, additional, banks = BankFile(extended).read(layout=3)
        if loops.keys() & additional.keys():
            raise ValueError(f"duplicate ID across legacy and extended records in {project}")
        loops.update(additional)

    ordered_ids = [loop_id for bank in banks for loop_id in bank]
    if len(ordered_ids) != len(set(ordered_ids)):
        raise ValueError(f"duplicate Autoloop ID in the pad assignments in {project}")
    missing = set(ordered_ids) - loops.keys()
    if missing:
        raise ValueError(f"pad assignments reference unknown Autoloop IDs {sorted(missing)} in {project}")
    # An edited extended map can retain named records with no pad assignment.
    # The bank arrays determine what the operator can actually select.

    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(("bank", "bank_name", "pad", "name", "bars", "timeline_file"))
    for bank_number, (bank_name, slots) in enumerate(zip(names, banks), 1):
        for pad, loop_id in enumerate(slots, 1):
            name, bars, _ = loops[loop_id]
            writer.writerow((bank_number, bank_name, pad, name, bars, f"SSAutoLoop{loop_id + 1}.ssfile"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="path to a SoundSwitch project directory")
    args = parser.parse_args()
    try:
        export(args.project, sys.stdout)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
