---
name: dj-finish-pn-mik
description: Validate and promote completed Platinum Notes outputs, preserve original audio backups, remove terminal _PN suffixes, and check Mixed In Key readiness. Use when the user returns after manual PN/MIK or requests post-PN cleanup, including a small standalone gig folder. Does not run PN/MIK or consolidate a library.
metadata:
  version: "0.2.0"
---

Use the job's source-to-staging mapping and bundled helpers; read `references/workflow.md`. Accept a standalone folder too: first create a scoped inventory/plan so the same checks and backups apply. Never assume PN output count or require Pioneer metadata for simple cleanup.

- Skip the manifest rows marked for intake reuse. They retain their original library files and need no PN copies. Resolve review rows before finalizing. Inspect staged files once. Pair terminal `_PN` case-insensitively with the exact original stem/extension. Preserve significant whitespace until a saved mapping explicitly changes it. A suffix is not proof of completed processing; absence of `_PN` is not proof of unprocessed audio. Existing PlatinumNotes tags can support prior processing, not guarantee quality.
- Fully decode processed audio, compare duration and audio correspondence with the originals, and measure timing at multiple points. One damaged file must not be silently promoted or excluded from the playlist. Identify it and ask whether to reprocess, use an intact original/existing recording, or exclude it. Missing MIK never implies exclusion: the user's explicit choice controls.
- Save a promotion plan and hashes before changing files. Back up originals outside the active audio folder; recheck hashes, promote each PN output without overwrite, and verify final/backup bytes. Journal progress; restore the current pair on failure and reconcile earlier completed pairs before resuming.
- Remove only the terminal PN suffix, apply approved remaining filename cleanup, preserve meaningful event-order numbers, and update original-export → prepared-file mappings. Preserve tags and audio bytes.
- Check MIK key/energy comments independently of PN. If the user asked for PN-only cleanup, finish that work and report that MIK remains manual; do not block the authorized cleanup. If ready for playlist intake, pause for missing MIK unless the user approves a named exception. Never invent key/energy.

Return file counts, exact prepared folder, backup location and named exceptions. Leave PDFs and unrelated files untouched. Advance to duplicate audit only when requested. Keep PN, MIK, and playback checks manual.

Use `dj_playlist_batch.py validate` for a shared batch. Validate in-place PN as well as separate outputs. Check full decode, waveform correspondence, timing and readable MIK independently. Accept a blank MIK comment only for a named approved track. PN and MIK are manual.

## Handoff cleanup

Keep one job folder and one verified recovery copy per audio file. The bundled workflow uses temporary waveform scratch and removes it when each command exits. Keep the manifest, delivered playlist, and validation records. At handoff, run the project's `scripts/review_dj_cleanup.py` inventory and use `--plan-waveforms` for any older job caches. Apply a reviewed waveform plan with `--purge-waveforms`. Keep active staging and original media needed for recovery.
