---
name: dj-consolidate-playlist
description: Audit prepared DJ tracks against GIG_Music and a saved Traktor collection, resolve duplicate and cue/grid conflicts with the user, then consolidate approved files and deliver a validated ordered NML. Use for adding a playlist without breaking existing ones; excludes broad dead-link repair and unsolicited work on other playlists.
metadata:
  version: "0.2.0"
---

Use the bundled scripts and `references/workflow.md`. Default NEW files directly to `the configured music library`, with no new subfolders; existing reused recordings retain their existing paths. Use the source's embedded playlist name unless the user overrides it.

## Audit and decisions

Read the current job manifest and saved collection; snapshot the collection and record freshness. Use the persistent library index and content-hash audio cache, refreshing changed files and collection metadata rather than rereading/redecoding the entire library. Report physical file counts separately from unique recordings. Audit-only authorization permits reports, not music moves, renames, deletion, retagging or collection edits. Find recording matches across different names using metadata/duration candidates, decoded audio and aligned waveform evidence. Different hashes after PN do not prove a different recording; similar titles do not prove the same remix. Report confidence and unresolved/read-error cases.

Honor intake reuse decisions without sending those tracks through PN or copying or moving their library files. Compare cue type, button/slot, time, loop length, labels, BPM and grids. Separate small timing offsets, blank versus `n.n.` labels, missing/extra markers, button reassignment and major differences. Use the closest viable existing copy when explaining severity. About 14–25 ms is a close timing difference, not equivalent to a hotcue moving tens of seconds; it still merits measured audio alignment. A 60/120 BPM disagreement is a grid decision even if cue positions match.

Present per-track recommendations for major conflicts before mutation. Existing cues/grids are shared collection-track data, not independent per-playlist cue sets. Offer preserving existing metadata, an explicit non-destructive marker merge, or a separately named recording where both incompatible routines must coexist. Do not infer permission from a decisions JSON file; record decisions from the user's chat. Reuse existing authorization without repeatedly asking.

## Approved consolidation and NML

1. Save a final source-ID → chosen absolute path map and an approved decisions manifest. Never overwrite or rename an existing library file. If the same filename names a different recording, resolve a distinct incoming name first. A reuse decision requires a verified recording match and an actual readable file.
2. Preflight the full NML before copying/moving. Preserve chosen existing entries and grids; apply only approved cue/comment changes. For source-derived cues on processed/reused audio, use measured, consistent per-track timing evidence; never a blanket offset. Preserve original sequence, not filename sorting.
3. COPY new files by default, as requested for this workflow; MOVE only when explicitly requested. Use exclusive creation, recheck hashes, journal each step and verify destination bytes. Keep staging recoverable until requested cleanup. Reconcile a partial journal; never blindly rerun a move plan.
4. Validate all final paths, count/order, cue/loop/button data, grids, BPM and available MIK comments against source and approved existing data. Verify existing library audio hashes and saved collection are unchanged. Record missing-MIK exceptions, not invented values or an unconditional zero-issue claim.
5. Deliver the clickable NML named after the playlist, its full folder path/filename, count, new/reused totals and material exceptions immediately. Replace filename-unsafe separators when needed; preserve the playlist name inside the NML. The default delivery is an NML for manual import. Call out cue merges that require acceptance. Distinguish verified saved-collection installation from the user's in-app check.

Keep Traktor closed for an explicitly requested saved-collection install. Never edit a running app's collection, silently repair dead links, or touch unrelated playlists. Collection repair is a separate, explicitly scoped future workflow. Inspect staging before cleanup: a folder reused for a new ZIP is not disposable old-job material.

Use the bundled `dj_playlist_batch.py prepare` for the post-PN batch. An explicitly requested direct saved-collection import can then use `install` with Traktor closed and a receipt, followed by `verify`. Playback verification stays manual and is recorded separately with `confirm-smoke-test`.

## Handoff cleanup

Keep one job folder and one verified recovery copy per audio file. The bundled workflow uses temporary waveform scratch and removes it when each command exits. Keep the manifest, delivered playlist, and validation records. At handoff, run the project's `scripts/review_dj_cleanup.py` inventory and use `--plan-waveforms` for any older job caches. Apply a reviewed waveform plan with `--purge-waveforms`. Keep active staging and original media needed for recovery.
