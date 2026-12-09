#!/usr/bin/env python3
"""Read the saved fixture patch, Static Looks, and Autoloop lanes from the three snapshots."""

import argparse
from collections import defaultdict
import csv
from dataclasses import dataclass, field
import io
from pathlib import Path
import re
import struct

from read_autoloops import export
from read_static_looks import read_looks


@dataclass(frozen=True)
class Snapshot:
    logical_offset: int
    fixture_count: int
    first_look: str
    look_count: int
    groups: int


SNAPSHOTS = {
    "diamond": Snapshot(122248, 29, "Static Ice White", 128, 10),
    "big-rig": Snapshot(46597, 18, "Static - Amber White", 32, 9),
    "arrie": Snapshot(136266, 31, "Walls · Champagne", 128, 12),
}


def words(data, offset, count=1):
    return struct.unpack_from(f"<{count}I", data, offset)


def label(data, offset):
    (length,) = words(data, offset)
    end = offset + 4 + length * 2
    value = data[offset + 4:end].decode("utf-16-le")
    if not value.endswith("\0") or end > len(data):
        raise ValueError(f"invalid label at byte {offset}")
    return value[:-1], end


def directory(data):
    start, = words(data, 12)
    signature, count, negative, marker = words(data, start, 4)
    if (signature, negative, marker) != (1, (-count) % (2 ** 32), 1):
        raise ValueError("unrecognized object directory")
    for index in range(count):
        offset, length, unused, flag = words(data, start + 16 * (index + 1), 4)
        if unused or flag != 1 or offset + length > start:
            raise ValueError("invalid object directory entry")
        yield offset, length


def profiles(data, end):
    prefixes = list(re.finditer(rb'\x0e\0\0\0\x01\0\0\0', data[:end]))
    catalog = []
    for prefix in prefixes:
        name_start = prefix.end()
        (size,) = words(data, name_start)
        manufacturer_start = name_start + 4 + size * 2 + 4
        if not 1 < size < 100 or manufacturer_start + 4 > end:
            continue
        if words(data, manufacturer_start - 4) != (1,):
            continue
        (size,) = words(data, manufacturer_start)
        if not 1 < size < 40:
            continue
        name, _ = label(data, name_start)
        manufacturer, finish = label(data, manufacturer_start)
        if name.isprintable() and manufacturer.isprintable():
            catalog.append((prefix.start(), data[finish + 4:finish + 20], manufacturer, name))

    result = {}
    mode_marker = re.compile(rb'\x01\0\0\0([\x02-\x20])\0\0\0')
    mode_text = re.compile(r'(?:(?:\d+ Channel |Extended |Standard )Mode|Mode:? \d+)\x00', re.I)
    for index, (offset, guid, manufacturer, name) in enumerate(catalog):
        stop = catalog[index + 1][0] if index + 1 < len(catalog) else end
        modes = []
        for match in mode_marker.finditer(data, offset, stop):
            size = match.group(1)[0]
            after = match.end()
            value = data[after:after + size * 2].decode("utf-16-le", errors="replace")
            if mode_text.fullmatch(value):
                (channels,) = words(data, after - 12)
                modes.append((value[:-1], channels))
        result[guid] = manufacturer, name.strip(), modes
    return result


@dataclass
class Fixture:
    reference: int
    manufacturer: str
    model: str
    mode: str
    footprint: int
    start: int
    patch_flag: int
    fixture_ids: list[int] = field(default_factory=list)

    def address(self):
        universe, index = divmod(self.start, 512)
        return f"U{universe + 1}.{index + 1:03d}"

    def key(self):
        return f"{self.address()} {self.model}"


def read_physical_patch(data):
    entries = list(directory(data))
    catalog = profiles(data, entries[0][0])
    fixtures = {}
    owners = {}
    parent = None
    parent_end = 0
    for offset, length in entries:
        identifier, kind = words(data, offset, 2)
        reference = identifier & 0x7fffffff
        if kind == 1:
            start = offset + length - 37
            guid = data[start:start + 16]
            flag, mode, address = struct.unpack_from("<BII", data, start + 16)
            manufacturer, name, modes = catalog[guid]
            mode_name, footprint = modes[mode]
            if not 1 <= footprint <= 512 or flag not in (0, 1):
                raise ValueError(f"unknown fixture settings at byte {offset}")
            parent = reference
            parent_end = offset + length
            fixtures[reference] = Fixture(reference, manufacturer, name, mode_name, footprint, address, flag)
        elif kind == 2 and offset < parent_end:
            owners[reference] = parent
        elif kind != 2:
            raise ValueError(f"unknown fixture object type {kind}")
    return fixtures, owners


def read_patch(data, snapshot):
    fixtures, owners = read_physical_patch(data)
    if len(fixtures) != snapshot.fixture_count:
        raise ValueError(f"expected {snapshot.fixture_count} patched fixtures, found {len(fixtures)}")

    offset = snapshot.logical_offset
    (count,) = words(data, offset)
    logical = {}
    for index in range(count):
        kind, zero1, zero2, entry, marker1, child, marker2 = words(data, offset + 4, 7)
        if (kind, zero1, zero2, entry, marker1, marker2) != (7, 0, 0, index + (9 if count == 18 else 0), 1, 1):
            raise ValueError(f"unexpected logical fixture at byte {offset}")
        _, end = label(data, offset + 32)
        _, size = words(data, end, 2)
        offset = end + 8 + 4 * size
        (fixture_id,) = words(data, offset)
        owner = owners[child]
        fixtures[owner].fixture_ids.append(fixture_id)
        if fixture_id in logical:
            raise ValueError(f"duplicate logical fixture {fixture_id}")
        logical[fixture_id] = owner
    if any(not fixture.fixture_ids for fixture in fixtures.values()):
        raise ValueError("a patched fixture has no logical fixture lanes")
    groups, lanes, lane_groups = read_lane_groups(data, offset + 4, logical, snapshot.groups)
    return fixtures, logical, groups, lanes, lane_groups


def read_lane_groups(data, start, logical, expected_groups):
    marker = re.compile(rb"\x03\0\0\0\x02\0\0\0....\x01\0\0\0", re.S)
    groups = {}
    lanes = {}
    lane_groups = {}
    group_id = None
    remaining = 0
    for match in marker.finditer(data, start):
        if len(groups) == expected_groups and remaining == 0:
            break
        (identifier,) = words(data, match.start() + 8)
        name, after = label(data, match.end())
        (target,) = words(data, after)
        if not remaining:
            echoed, end = label(data, after + 4)
            remaining, version = words(data, end, 2)
            if target != 1 or name != echoed or version != 1 or not remaining:
                raise ValueError(f"invalid fixture lane group {name}")
            group_id = identifier
            groups[group_id] = set()
        else:
            if identifier in lanes:
                raise ValueError(f"duplicate fixture lane {identifier}")
            owner = logical[target]
            lanes[identifier] = owner
            lane_groups[identifier] = group_id
            groups[group_id].add(owner)
            remaining -= 1
    if len(groups) != expected_groups or remaining or set(lanes.values()) != set(logical.values()):
        raise ValueError("incomplete venue lane mapping")
    return groups, lanes, lane_groups


def resolve_static(ids, logical, lanes, groups):
    owners = set()
    unknown = set()
    for identifier in ids:
        if identifier in logical:
            owners.add(logical[identifier])
        elif identifier in lanes:
            owners.add(lanes[identifier])
        elif identifier in groups:
            owners.update(groups[identifier])
        else:
            unknown.add(identifier)
    return owners, unknown


def fmt_ids(ids):
    return "; ".join(str(value) for value in sorted(ids))


def fixture_labels(ids, fixtures):
    ids = sorted(ids, key=lambda identifier: (fixtures[identifier].start, identifier))
    return "; ".join(fixtures[identifier].key() for identifier in ids)


def table(data, start, record_format):
    (size,) = words(data, start)
    if size > 5000:
        raise ValueError(f"unrecognized cue table at byte {start}")
    after = start + 4 + size * struct.calcsize(record_format)
    if after > len(data):
        raise ValueError(f"truncated cue table at byte {start}")
    return list(struct.iter_unpack(record_format, data[start + 4:after])), after


def static_rows(data, snapshot, fixtures, logical, lanes, groups):
    entries = list(read_looks(data, snapshot.first_look))
    if len(entries) != snapshot.look_count or words(data, entries[0][0] - 16) != (32,):
        raise ValueError("unexpected Static Look bank structure")
    for index, (offset, name, _) in enumerate(entries):
        current = offset + len(name.encode("utf-16-le")) + 2
        maps = []
        for record_format in ("<Id", "<Id", "<III", "<I16s", "<IIII"):
            values, current = table(data, current, record_format)
            maps.append(values)
        if index + 1 < len(entries) and index != 31 and current != entries[index + 1][0] - 12:
            raise ValueError(f"unexpected end of Static Look {index + 1}")
        if index == 32 and words(data, offset - 16) != (2,):
            raise ValueError("unrecognized extended Static Look block")
        if index == 127:
            (footer,) = words(data, 8)
            extension_size = 25
            if footer - current != 128 * extension_size or any(
                words(data, current + ordinal * extension_size) != (6,) for ordinal in range(128)
            ):
                raise ValueError("unexpected Static Look extension records")
        intensity, strobe, colors, positions, attributes = maps
        referenced = {record[0] for group in maps[:4] for record in group}
        referenced.update(row[1] for row in attributes)
        direct, unknown = resolve_static(referenced, logical, lanes, groups)
        positive, _ = resolve_static({fixture_id for fixture_id, value in intensity if value > 0}, logical, lanes, groups)
        zero, _ = resolve_static({fixture_id for fixture_id, value in intensity if value == 0}, logical, lanes, groups)
        yield {
            "bank": index // 32 + 1, "slot": index % 32 + 1,
            "name": name, "stored_parameters": bool(referenced),
            "explicit_fixtures": fixture_labels(direct, fixtures),
            "positive_intensity_fixtures": fixture_labels(positive, fixtures),
            "zero_intensity_fixtures": fixture_labels(zero, fixtures),
            "intensity_ids": fmt_ids(fixture_id for fixture_id, _ in intensity),
            "strobe_ids": fmt_ids(row[0] for row in strobe),
            "color_ids": fmt_ids(row[0] for row in colors),
            "position_ids": fmt_ids(row[0] for row in positions),
            "attribute_ids": fmt_ids(row[1] for row in attributes),
            "unmatched_fixture_ids": fmt_ids(unknown),
            "venue_byte_offset": offset,
        }


TRACK = bytes.fromhex("04000000010000000100000000000000")
TRACK_END = bytes.fromhex("010000000100000000000000")
SEPARATOR = bytes.fromhex("0100000000000000010000000100000001000000000000000000000000005940010100000001000000000000000000")
DEFAULT_SUFFIX = bytes.fromhex("0000000080808080010000000000000080808080010000000000000080808080010000000100000000000000")


def empty_track(track):
    if len(track) < 116:
        return False
    # Word 10 is a parent reference and the dictionary contains cue definitions.
    # Neither represents a programmed event.
    if words(track, 20, 5) != (0, 0xffffffff, 1, 1, 0):
        return False
    if words(track, 44, 6) != (0x80808080, 1, 0, 0x80808080, 2, 1):
        return False
    (cue_count,) = words(track, 68)
    return 72 + 20 * cue_count + len(DEFAULT_SUFFIX) == len(track) and track.endswith(DEFAULT_SUFFIX)



def intensity_state(track):
    """Read the first track envelope as normalized unsigned 32-bit samples."""
    (count,) = words(track, 20)
    end = 24 + 17 * count
    if end > len(track):
        raise ValueError("truncated intensity envelope")
    if not count:
        return None
    positive = False
    for kind, start, finish, value, _ in struct.iter_unpack("<IIIIB", track[24:end]):
        if kind != 2 or start > finish:
            raise ValueError("unrecognized intensity event")
        positive |= value > 0
    return positive


def read_loop(path, venue_guid):
    data = path.read_bytes()
    if data[28:44] != venue_guid or words(data, 20) != (1,) or words(data, 44) != (3,):
        raise ValueError(f"{path.name} does not target the audited venue")
    (count,) = words(data, 48)
    starts = [
        match.start() - 4 for match in re.compile(re.escape(TRACK)).finditer(data, 52)
        if match.start() == 56 or data[match.start() - 16:match.start() - 4] == TRACK_END
    ]
    separators = [
        match.start() for match in re.finditer(re.escape(SEPARATOR), data)
        if data[match.start() - 12:match.start()] == TRACK_END
    ]
    master = None
    if words(data, 12) != (0,):
        # This legacy loop includes indexed inline objects in addition to the lanes.
        indexed = list(directory(data))
        starts += [offset + 16 for offset, _ in indexed if data[offset + 20:offset + 36] == TRACK]
        starts.sort()
        master_offsets = [
            match.start() for match in re.finditer(re.escape(struct.pack("<4I", 2, 4, 1, 1)), data)
            if data[match.start() - 19:match.start()] == SEPARATOR[-19:]
        ]
        if len(master_offsets) != 1 or not indexed:
            raise ValueError(f"unexpected indexed master track in {path.name}")
        # The indexed variant has a separate 9-byte final-track suffix.
        master = master_offsets[0]
        separators = [master - len(SEPARATOR) - 9]
    if len(starts) != count or len(separators) != 1 or starts and separators[0] <= starts[-1]:
        raise ValueError(f"unexpected track boundaries in {path.name}")
    ids = [words(data, start)[0] for start in starts]
    if ids != sorted(set(ids)):
        raise ValueError(f"non-unique track IDs in {path.name}")
    if master is None:
        master = separators[0] + len(SEPARATOR)
    if words(data, master, 4) != (2, 4, 1, 1):
        raise ValueError(f"unexpected master track in {path.name}")
    tracks = {
        identifier: data[start:end]
        for identifier, start, end in zip(ids, starts, starts[1:] + separators)
    }
    changed = {identifier for identifier, track in tracks.items() if not empty_track(track)}
    try:
        levels = {identifier: intensity_state(track) for identifier, track in tracks.items()}
        master_level = intensity_state(data[master:])
    except ValueError as exc:
        raise ValueError(f"{path.name}: {exc}") from exc
    return len(tracks), changed, levels, master_level


def patch_rows(fixtures):
    for fixture in sorted(fixtures.values(), key=lambda item: (item.start, item.reference)):
        overlaps = {
            other.reference for other in fixtures.values()
            if other.reference != fixture.reference
            and fixture.start < other.start + other.footprint
            and other.start < fixture.start + fixture.footprint
        }
        universe, index = divmod(fixture.start, 512)
        yield {
            "fixture_record": fixture.reference, "fixture_ids": fmt_ids(fixture.fixture_ids),
            "manufacturer": fixture.manufacturer, "fixture": fixture.model,
            "universe": universe + 1, "start_address": index + 1,
            "last_address_in_universe": index + fixture.footprint,
            "mode": fixture.mode, "channels": fixture.footprint,
            "stored_patch_flag": fixture.patch_flag,
            "overlapping_fixture_records": fmt_ids(overlaps),
        }


def classify_fixture_intensity(lanes, lane_groups, levels, master_level):
    positive = set()
    zero = set()
    unspecified = set()
    for lane, owner in lanes.items():
        level = levels.get(lane)
        if level is None:
            level = levels.get(lane_groups[lane])
        if level is None:
            level = master_level
        if level is True:
            positive.add(owner)
        elif level is False:
            zero.add(owner)
        else:
            unspecified.add(owner)
    return positive, zero - positive - unspecified, unspecified - positive


def loop_rows(project, venue_guid, fixtures, logical, groups, lanes, lane_groups):
    stream = io.StringIO()
    export(project, stream)
    for row in csv.DictReader(io.StringIO(stream.getvalue())):
        count, programmed, levels, master_level = read_loop(project / row["timeline_file"], venue_guid)
        direct = {lanes[identifier] for identifier in programmed if identifier in lanes}
        group_fixtures = {owner for identifier in programmed if identifier in groups for owner in groups[identifier]}
        unmatched = programmed - lanes.keys() - groups.keys()
        fallback = {logical[identifier] for identifier in unmatched if identifier in logical}
        positive, zero, unspecified = classify_fixture_intensity(lanes, lane_groups, levels, master_level)
        yield row | {
            "fixtures_with_positive_saved_intensity": fixture_labels(positive, fixtures),
            "fixtures_with_only_zero_saved_intensity": fixture_labels(zero, fixtures),
            "fixtures_without_resolved_intensity": fixture_labels(unspecified, fixtures),
            "explicit_fixture_tracks": fixture_labels(direct, fixtures),
            "explicit_group_tracks": fixture_labels(group_fixtures, fixtures),
            "matching_fixture_ids_without_saved_lane": fixture_labels(fallback, fixtures),
            "unmatched_track_ids_matching_logical_fixture_id": fmt_ids(unmatched & logical.keys()),
            "master_intensity": intensity_label(master_level),
            "programmed_track_ids": fmt_ids(programmed),
            "unmatched_programmed_track_ids": fmt_ids(unmatched - logical.keys()),
            "stored_track_count": count,
        }


def intensity_label(level):
    return {True: "positive", False: "zero only", None: "unspecified"}[level]


def write_csv(path, records):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    reports = {}
    for slug, snapshot in SNAPSHOTS.items():
        project = args.root / "native" / f"{slug}.ssproj"
        data = (project / "SoundSwitchVenues.bin").read_bytes()
        fixtures, logical, groups, lanes, lane_groups = read_patch(data, snapshot)
        reports[f"{slug}-fixtures.csv"] = list(patch_rows(fixtures))
        reports[f"{slug}-static-look-audit.csv"] = list(static_rows(data, snapshot, fixtures, logical, lanes, groups))
        reports[f"{slug}-autoloop-audit.csv"] = list(loop_rows(project, data[28:44], fixtures, logical, groups, lanes, lane_groups))
    for filename, rows in reports.items():
        write_csv(args.root / "configurations" / filename, rows)


if __name__ == "__main__":
    main()
