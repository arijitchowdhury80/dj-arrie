#!/usr/bin/env python3
"""Observe Art-Net from SoundSwitch and record the output for one operator action."""

import argparse
import json
from pathlib import Path
import socket
import struct
import time

# Wall PARs use the 10-channel Both Lighting profile in the audited aRRIe and Diamond copies.
WALLS = {"A": 6, "B": 16}


def decode(packet):
    if len(packet) < 18 or packet[:10] != b"Art-Net\0\x00\x50":
        return None
    version = struct.unpack_from(">H", packet, 10)[0]
    port_address = struct.unpack_from("<H", packet, 14)[0]
    size = struct.unpack_from(">H", packet, 16)[0]
    if version < 14 or port_address >= 32768 or not 2 <= size <= 512 or size % 2:
        return None
    if len(packet) != 18 + size:
        return None
    return port_address, packet[18:]


def channel_summary(frames, address):
    index = address - 1
    samples = [list(frame[index:index + 10]) for frame in frames if len(frame) >= index + 10]
    if not samples:
        return {"dmx_start": address, "complete_frames": 0}
    return {
        "dmx_start": address,
        "complete_frames": len(samples),
        "master_range": [min(row[0] for row in samples), max(row[0] for row in samples)],
        "distinct_color_states_while_lit": len({tuple(row[1:7]) for row in samples if row[0]}),
    }


def summarize(frames):
    walls = {name: channel_summary(frames, start) for name, start in WALLS.items()}
    observed = [row for row in walls.values() if row["complete_frames"]]
    dominant_pairs = set()
    for frame in frames:
        if len(frame) < 19:
            continue
        # U1.006 and .016 each start with master, red, green, blue.
        # A tie is intentionally excluded from the simple red/blue probe.
        a, b = frame[5:9], frame[15:19]
        if a[0] and b[0] and a[1] != a[3] and b[1] != b[3]:
            dominant_pairs.add(("red" if a[1] > a[3] else "blue", "red" if b[1] > b[3] else "blue"))
    if not frames:
        status = "no-selected-universe"
    elif not observed:
        status = "wall-channels-not-carried"
    elif all(row["master_range"][1] == 0 for row in observed):
        status = "wall-masters-zero"
    else:
        status = "wall-master-positive"
    return {
        "status": status,
        "wall_groups": walls,
        "observed_lit_red_blue_pairs": sorted(dominant_pairs),
        "red_blue_exchange_observed": {("red", "blue"), ("blue", "red")} <= dominant_pairs,
    }


def observe(bind, seconds, universe, source_ip):
    frames = []
    observed = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.bind((bind, 6454))
        end = time.monotonic() + seconds
        print(f"Listening for Art-Net on {bind}:6454 for {seconds:g} seconds", flush=True)
        while (remaining := end - time.monotonic()) > 0:
            receiver.settimeout(remaining)
            try:
                packet, peer = receiver.recvfrom(2048)
            except socket.timeout:
                break
            if source_ip is not None and peer[0] != source_ip:
                continue
            result = decode(packet)
            if result is None:
                continue
            address, payload = result
            key = f"{peer[0]} port-address {address}"
            observed[key] = observed.get(key, 0) + 1
            if address == universe:
                frames.append(payload)
    return observed, frames


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", help="label for the operator action being observed")
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--seconds", type=float, default=20)
    parser.add_argument("--artnet-universe", type=int, default=0, help="zero-based Art-Net port-address")
    parser.add_argument("--source-ip", help="only count frames from this source IP")
    parser.add_argument("--output", type=Path, required=True, help="write a new JSON evidence file")
    args = parser.parse_args()
    if not 0 < args.seconds <= 180 or not 0 <= args.artnet_universe < 32768:
        parser.error("use a duration from 0 to 180 seconds and an Art-Net port-address from 0 to 32767")
    if args.output.exists():
        parser.error(f"output already exists: {args.output}")
    try:
        observed, frames = observe(args.bind, args.seconds, args.artnet_universe, args.source_ip)
        result = summarize(frames) | {
            "action": args.action,
            "selected_artnet_port_address": args.artnet_universe,
            "observed_sources_and_port_addresses": observed,
            "selected_frames": len(frames),
        }
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
    except OSError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
