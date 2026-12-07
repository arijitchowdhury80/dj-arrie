#!/usr/bin/env python3
"""Inspect decoded audio and compare protected lossless PCM ranges."""

import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def capture(*args):
    return subprocess.run(args, capture_output=True, check=True, text=True).stdout


def probe(path):
    data = json.loads(capture(
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=codec_name,sample_rate,channels,channel_layout,bit_rate,duration_ts,time_base",
        "-of", "json", str(path),
    ))
    if not data["streams"]:
        raise ValueError(f"No audio stream in {path}")
    return data["streams"][0]


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect(path):
    stream = probe(path)
    scan = subprocess.run([
        "ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-xerror",
        "-i", str(path), "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-",
    ], capture_output=True, check=True, text=True)
    summary = scan.stderr.rsplit("Summary:", 1)[-1]
    measured = {}
    for key, label, unit in [
        ("integrated_lufs", "I", "LUFS"),
        ("loudness_range_lu", "LRA", "LU"),
        ("true_peak_dbtp", "Peak", "dBFS"),
    ]:
        value = re.search(rf"^\s+{label}:\s+(-inf|[+-]?\d+(?:\.\d+)?)\s+{unit}\s*$", summary, re.M)
        if not value:
            raise ValueError(f"FFmpeg did not report {key} for {path}")
        measured[key] = float(value[1]) if value[1] != "-inf" else None
    return {"file": str(path), "sha256": file_hash(path), "audio": stream, **measured}


def pcm_frames(stream):
    if stream["codec_name"] not in ("pcm_s16le", "pcm_s24le", "pcm_s32le",
                                     "pcm_s16be", "pcm_s24be", "pcm_s32be"):
        raise ValueError("PCM comparison requires signed 16-, 24-, or 32-bit integer PCM")
    if "duration_ts" not in stream:
        raise ValueError("The PCM stream has no sample duration to verify")
    frames = int(stream["duration_ts"]) * Fraction(stream["time_base"]) * int(stream["sample_rate"])
    if frames.denominator != 1:
        raise ValueError("The container duration does not resolve to a whole PCM frame")
    return int(frames)


def decoded_hash(path, start, end):
    return capture(
        "ffmpeg", "-v", "error", "-nostdin", "-xerror", "-i", str(path), "-map", "0:a:0",
        "-af", f"atrim=start_sample={start}:end_sample={end}",
        "-c:a", "pcm_s32le", "-f", "hash", "-hash", "sha256", "-",
    ).strip().split("=", 1)[1]


def compare(reference, candidate, start, end):
    ref = probe(reference)
    alt = probe(candidate)
    for field in ("sample_rate", "channels", "channel_layout"):
        if ref.get(field) != alt.get(field):
            raise ValueError(f"Audio {field} differs")
    ref_frames = pcm_frames(ref)
    alt_frames = pcm_frames(alt)
    if end is None:
        if ref_frames != alt_frames:
            raise ValueError("Full lengths differ for an open-ended protected range")
        end = ref_frames
    if not 0 <= start < end <= min(ref_frames, alt_frames):
        raise ValueError("Protected range must be nonempty and inside both files")
    left = decoded_hash(reference, start, end)
    right = decoded_hash(candidate, start, end)
    return {
        "reference": str(reference), "candidate": str(candidate),
        "start_sample": start, "end_sample_exclusive": end, "frames_compared": end - start,
        "reference_pcm_sha256": left, "candidate_pcm_sha256": right, "identical": left == right,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    scan = modes.add_parser("inspect", help="Decode and measure the named audio files")
    scan.add_argument("files", nargs="+", type=Path)
    match = modes.add_parser("compare-pcm", help="Verify a protected lossless sample range")
    match.add_argument("reference", type=Path)
    match.add_argument("candidate", type=Path)
    match.add_argument("--start-sample", required=True, type=int)
    match.add_argument("--end-sample", type=int)
    args = parser.parse_args()
    try:
        if args.mode == "inspect":
            print(json.dumps([inspect(path) for path in args.files], indent=2))
            return 0
        result = compare(args.reference, args.candidate, args.start_sample, args.end_sample)
        print(json.dumps(result, indent=2))
        return 0 if result["identical"] else 1
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", None) or str(error)
        print(detail.strip(), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
