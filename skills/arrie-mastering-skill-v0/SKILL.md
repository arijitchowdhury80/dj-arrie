---
name: arrie-mastering-skill-v0
description: Master a DJ edit, mashup, or music track from a stereo mix using source checks, level-matched listening, targeted processing, and export verification. Use for mastering, comparing candidates, preserving arrangement or tail, and preparing an artist-approved WAV or DJ MP3.
metadata:
  short-description: Evidence-led mastering for DJs and musicians
---

# aRRIe-Mastering-skill-v0

Use this workflow to take an identified mix through four layers in order. An artifact can be technically verified while the artist's listening decision is still open. Use the [operating reference](references/method.md) for commands, review fields, and edge cases. See the [skill documentation](docs/README.md) for the workflow diagram, handbook and execution plan.

## Before Layer 1 · Source fit

For edits and mashups, identify the source versions, key, tempo, energy, and arrangement. Verify likely phrase and downbeat anchors by listening and use measured offsets when matching source audio. Preserve intentional key movement, tempo changes, sync, and silence. For a single finished track, note these attributes when they explain its sound. Use the mix's own arrangement as the section map. Treat musical fit as production context and record unknowns.

## Layer 1 · Set the listening standard

Hash and identify the exact mix and source files. Prefer the approved native-resolution lossless mix. When only a lossy stereo export is available, record its lineage. Capture the focal elements, intended dynamics, boundaries to preserve, and formats and peak limits for the intended destinations. Listen through from first sound to tail at a stable monitor level before designing any new processing. A gain-only comparison is a useful control when loudness is the variable.

**Advance with** a named input, a section map and listening goals specific enough for an evaluator to confirm.

## Layer 2 · Locate and diagnose

Measure full-track and section loudness, true peak, timing, tonal distribution and mono behavior as relevant. Start with FFmpeg and ffprobe. Use local frequency analysis, waveform correlation or source alignment only where needed. Compare the same regions in stereo and mono. Confirm what actually changes at the problem moment. For a mashup, identify which source is present and which phrase should lead. Raise proposals with time, audible symptom, affected layer or band, and confidence. Separate measured findings, model observations and human listening.

**Advance with** a specific change to test, or a defensible decision to preserve the mix. Model lyric/source guesses and a low band reading alone are insufficient to diagnose masking.

## Layer 3 · Test the smallest useful change

Compare matched musical excerpts at the same perceived loudness. Trial one change at a time, using a gain-only control and an unprocessed or previously approved comparison. Prefer a verified native track or stem for a localized vocal conflict. If unavailable, only test source-assisted editing when timing, isolation and collateral change can be checked. If a model is used for listening, plant a known alteration and an exact repeat and check that it passes the controls. Flag inconclusive comparisons. Use limiting, EQ or compression when they solve an evidenced problem or a stated delivery requirement. Derive settings from the track and preserve source files and earlier comparisons.

**Advance with** artist/listener evidence for an audible improvement, or a specific technical benefit and a listening result with no detected objection. Drop optional changes that earn no preference. Describe the evidence level precisely.

## Layer 4 · Verify and learn

Decode the exact written WAV and actual delivery encode. Verify runtime, format, timing, loudness, true peak and protected regions. Compare protected lossless PCM ranges at native rate and recorded sample boundaries. Recheck the intended decay in lossy playback. Listen to the complete export on a named system and record artist approval by file hash. Preserve the video cue clock where relevant. Keep release, public publishing and artist approval as separate events.

Use `scripts/audio_qc.py` for full-decode levels, file identity and PCM-range verification. Technical QC is repeatable and can run unattended. The artist retains the final listening decision. Record one concrete lesson and the source mix type from each new job before changing a future version of this skill. Keep per-song values in that job's history.
