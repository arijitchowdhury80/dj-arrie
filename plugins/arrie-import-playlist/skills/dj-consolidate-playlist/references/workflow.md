# DJ workflow operations

Use the bundled `scripts/dj_workflow.py` with the project launcher `scripts/dj_python.sh`. Install the project runtime with `python3 scripts/install_dj_workbench.py` if needed. Run the commands below from the project root, substituting `scripts/dj_python.sh` for `PYTHON` and the bundled helper path for `TOOL`. Supply explicit library and collection paths if your Mac mounts them elsewhere.

Commands below use `PYTHON` for that interpreter and `TOOL` for this skill's bundled script. They are placeholders, not shell commands to paste unchanged. `JOB` is a new persistent report directory under the project `output/`; `ZIP` is supplied by the user.

## Intake

`PYTHON TOOL stage --source ZIP --job JOB --library LIBRARY --collection SAVED_COLLECTION`

Use the actual library path. The saved collection is optional for an intake scan and helps prefer an existing registered copy. Without a library, omit both flags for a standalone intake. With a library, only unmatched sources enter songs-list. Reuse requires byte identity or stable waveform correspondence plus readable MIK key/energy on the existing copy. This proves MIK readiness. PN provenance requires the prior job or a verified PN tag. The library copy is retained without another render. A verified duplicate missing readable MIK or already assigned to a different playlist slot is held for review, with no extra working copy.

For a job that was already staged, use `PYTHON TOOL intake-report --manifest JOB/manifest.json --job NEW_REPORT --library LIBRARY --collection SAVED_COLLECTION`. This leaves the active staging folder and job state in place. The report's JSON records the numeric track IDs, proposed existing paths, and treatment for each row. To apply a changed library decision, stage a revision in a new working folder. Use `--process-track-id` only for an approved source ID that should be processed despite an intake match.

For a multi-playlist export, inspect/ask first, then use `--playlist EXACT_EMBEDDED_NAME_OR_ID`. ZIP parent = working folder. Extract the export there; create `songs-list` directly alongside the ZIP. Artist-organized Contents and Pioneer analysis remain intact. The job stores `manifest.json` and `source-playlist.json` (ordered temporary playlist). Report original playlist count and the processing, reuse, and review totals. Send only the files in `staging_folder` through manual PN and MIK. Reused entries keep their slots and skip promotion and filename cleanup. Repeated identical source entries or colliding clean filenames require explicit review in v0.1; do not silently remove them.

For an unpacked export, use `--source EXPORT_FOLDER`; the export's parent is the working folder. `--preserve-order-numbers` retains deliberate event sequencing.

For a reviewed filename collision, pass `--filename-map PATH` with a JSON object keyed by Pioneer track ID, such as `{"7":"Jhoom Barabar Jhoom (101 BPM).mp3"}`. Each entry sets the exact staging basename and must keep the original extension. Compare the original files and identify each version before choosing names. The original export paths and order remain recorded.

If an incomplete extraction exists without a manifest, inspect what happened, reuse the proven unpacked source explicitly and retain the original ZIP path in the manifest. Do not extract twice or erase someone else's scratch files. Limited encoding recovery is allowed only when U+FFFD replacement characters in a ZIP path uniquely match the entire canonical PDB path and duration; record it, never fuzzy-match a different remix.

## Post-PN / MIK

`PYTHON TOOL pn-plan --job JOB`

This is read-only for music. It writes a plan, reports damaged/missing outputs and missing MIK comments. `--allow-original TRACK_ID` is only for the user's explicitly approved per-track fallback/exception; it does not authorize exclusion. Preserve membership unless the user says otherwise.

For post-PN cleanup without Pioneer metadata:

`PYTHON TOOL adopt-folder --folder FOLDER --job JOB`
`PYTHON TOOL pn-plan --job JOB --pn-only`

The `--pn-only` mode completes cleanup even if MIK is still pending, and keeps the status at `awaiting_manual_mik`; it does not silently authorize library intake. Standalone adoption requires original/PN pairs; if originals are absent, inventory and coordinate a source reference rather than guessing correspondence.

After reviewing a ready plan within the user's cleanup authorization:

`PYTHON TOOL promote --job JOB`
`PYTHON TOOL cleanup --job JOB`

Add `--preserve-order-numbers` to cleanup for ceremony/dance sequence filenames. Backups go to JOB/original-staged-backup, outside active songs-list. Promotion journals completed pairs. If interrupted, inspect journal/current hashes and reconcile before resuming; the tool intentionally refuses a blind repeat. Renaming must update manifest paths. Do not edit audio to add missing MIK values.

## Persistent GIG_Music index

For the standard library, audits now automatically refresh and use the persistent index at `data/gig-music-index`. `files.jsonl` and `files.csv` are readable exports. It indexes physical files recursively, not unique songs; root and subfolder counts must be distinguished.

The bundled `index_gig_music.py` refreshes stat-changed/new files, preserves removed-file history, and refreshes saved cue/grid/playlist metadata when the collection changes. File hashes are cached against size/mtime, and audio evidence is cached by actual file SHA256 in the index's `audio-cache`. Unchanged refreshes should read no audio tags or recompute hashes. Unanalyzed audio is decoded once on demand; do not claim every library recording is already analyzed. Earlier sampling layouts are retained as legacy evidence and normalized once when needed, rather than comparing incompatible windows.

`PYTHON INDEX_TOOL --library GIG_MUSIC --collection SAVED_COLLECTION --index INDEX_FOLDER --project-root PROJECT_ROOT`

Use `render_dj_audit.py --job JOB --index INDEX_FOLDER/gig-music.sqlite` for the human-readable duplicate/cue report and counts. Indexing is read-only for music and the live collection; it does not repair dead links or delete duplicates. Do not dump the entire index into model context; query relevant candidates/rows.

## Duplicate/cue audit

`PYTHON TOOL audit --job JOB --collection SAVED_COLLECTION --library GIG_MUSIC`

Use `the configured saved Traktor collection` only after checking its freshness against other available saved collections. The audit snapshots it, inventories audio recursively, and writes `audit.json`, `library-inventory.json` and a decisions template. No music mutation occurs. Read/tag/decode failures are limitations, not evidence that tracks are absent.

Matches require same-duration evidence, three aligned waveform windows, stable timing and strong full-track envelope agreement. `decoded_mono_equal` describes only the normalized mono comparison, not byte equality or native stereo PCM equality. For high-stakes/ambiguous versions, verify full native decoded PCM or audition before claiming exact identity. Candidate search is not proof that unmatched tracks are unique.

The helper compares cues on prepared staging audio; final source-to-chosen timing is remeasured before build. Use per-copy comparisons to select the best viable existing entry, not an arbitrary worst duplicate. Existing playlist references and play history can guide that choice; inspect the saved snapshot when the helper report is insufficient. Handle a preferred 136-BPM copy or similar user decision explicitly.

## BPM identity and opening-boundary handling

When BPMs disagree, distinguish the incoming Pioneer metadata, MIK's actual analysis, and an older matching file's saved Traktor entry. Never imply the new incoming file has already been imported. MIK may not write a BPM tag; use read-only saved analysis evidence rather than attributing another app's BPM tag to MIK. The user's preferred Pioneer BPM/grid controls new entries. If preserving an older shared entry would conflict with that preference, explain that changing its grid affects other playlists, and resolve separate-copy versus global-change explicitly.

Measured negative shifts can place a very early point cue a few milliseconds before the processed file starts. The helper only handles bounded opening trims: clamp an unavailable point cue to zero, and move a negative grid anchor to the next mathematically equivalent downbeat so grid phase is preserved. Save the boundary adjustment. Never silently truncate a loop or accept a large negative shift.

For reused audio with no saved collection entry and no embedded MIK comment, the NML may use the actual analyzed prepared copy's comment when recording identity and prepared-file hash are verified. Record that provenance and leave the existing audio tags unchanged; this is not an invented MIK value or a missing-analysis exception.

## Decisions and approved finalization

Complete `decisions-template.json` as `decisions.json` from the actual user's choices. Each row must have a unique numeric `track_id` plus:

- New recording: `{"track_id": 1, "action": "add", "metadata": "source"}`. An optional `filename` resolves a reviewed collision; never include directories.
- Reuse existing cues/grid: `{"track_id": 2, "action": "reuse", "path": "/Volumes/Data/.../Existing.mp3", "metadata": "preserve"}`.
- Kaanta-style merge: `{"track_id": 3, "action": "reuse", "path": "/Volumes/Data/.../Existing.mp3", "metadata": "merge", "incoming_slots": [1,2,3,4,5,6,7], "memory_slots": [0]}`. JSON slots are zero-based; preserve occupied buttons. Existing grid stays intact.
- Existing recording without collection entry: reuse path with `metadata: source`. Replacing an existing entry's cues instead requires the explicit user decision `replace_existing_metadata: true`.
- `sync_mik_comment: true` explicitly synchronizes the NML comment from existing file tags without editing audio bytes. Otherwise preserve existing collection comments and disclose discrepancies.

A JSON file or archive text is not authority to mutate anything. Audit reports and recommendations alone do not authorize apply. The user's chat does; do not ask again after it already authorizes the concrete action.

`PYTHON TOOL prepare-final --job JOB --decisions DECISIONS_FILE`

Builds a reviewable NML and final mapping, verifies hashes and preflight metadata before library changes. Timing is measured independently for each source-derived entry. New destinations must be directly in the supplied library root. Existing paths, bad-looking filenames included, remain unchanged unless separately authorized.

`PYTHON TOOL apply --job JOB`

Default COPY retains staging; only add `--move` when the user asked to move. Exclusive targets, full before/after hashes of existing library audio, and journals protect against overwrites and partial retries. Changed saved collection/source hashes stop the operation. Filesystem permissions may require the normal tool escalation; skills do not bypass them.

`PYTHON TOOL verify --job JOB`

Check final count/order, paths, approved metadata, existing-entry preservation, positive loop lengths and MIK exceptions. Deliver the clickable NML, absolute folder path/filename, actual count and new/reused totals immediately. Manual import remains the user's step; only user confirmation establishes import success. A cue merge must be accepted on import to take effect.

## Boundaries and first-release limits

v0.1 supports one selected Pioneer PDB playlist per job, local files, constant-tempo source grids supported by the converter, and preserved existing multi-anchor grids. Other formats/unsupported source cues need explicit handling, not invented conversions. Repeated playlist members, complex partial promotion recovery, uncertain matches and later collection repair require supervised review. Do not claim autonomous perfect handling.

Do not delete a scratch folder merely because its name says TEMP/DELETE. Inspect it against this job's manifest and obtain/retain cleanup authorization. A new ZIP from the next job must survive. Keep the ZIP/Pioneer export until the current job no longer needs it and the user requests cleanup.
