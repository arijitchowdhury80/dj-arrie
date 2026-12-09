# Use the playlist importer

The Finder action imports Pioneer playlist exports into a saved Traktor collection. It works on macOS and uses local files. Platinum Notes and Mixed In Key run separately under your control.

## Set up

Use Python 3.9 through 3.12 and the macOS command line tools. From the checkout:

```sh
python3 scripts/install_dj_workbench.py
python3 scripts/install_dj_workbench.py --check
python3 scripts/install_dj_finder_action.py
```

The installer creates a Python environment for this checkout, verifies the packaged skills, and registers the Finder action. Enable **Import to Traktor** in Finder’s Quick Actions if it is hidden.

Put your local paths in `~/.config/arrie-import-playlist/settings.json`. Use paths for the mounted volume on your Mac. The file stays outside the checkout.

```json
{
  "library": "/Volumes/DJ Music/GIG_Music",
  "collection": "/Volumes/DJ Music/Traktor/collection.nml",
  "pn_backup_folder": "/Volumes/DJ Music/Platinum Notes Backups"
}
```

These defaults show the layout the importer expects. The audio library must be under a mounted volume in `/Volumes` for Traktor path generation. Finder accepts any folder you choose for intake. The command-line launcher also accepts an `inbox` setting or a `--source` argument.

## From ZIP to Traktor

1. Put the Pioneer ZIPs directly in a folder. Right-click it, then choose **Quick Actions → Import to Traktor**. Pick the destination from the saved Traktor folder tree.
2. Review the playlists and track matches. The app extracts each ZIP under its own folder name and stages unmatched recordings in `songs-list` alongside the ZIPs. Existing verified recordings are reused.
3. Open `songs-list`. Run Platinum Notes, then Mixed In Key. Return to the window and choose **PN and MIK are done**. A saved batch can be reopened from Finder.
4. Resolve any reported file or recording differences. Quit Traktor before installing. The importer backs up the saved collection, writes the playlists, and reads the saved collection back to verify order, live paths, and selected metadata. Opening Traktor and spot-checking playback is recommended.
5. Choose **Review cleanup** to see the working files that can go to Trash. The source ZIPs stay where you put them. The app also checks for Platinum Notes backups created during this batch. New matching backups can be moved to Trash after verifying the import. Earlier or unrelated backups and files Traktor still references stay in place.

The import works with the tracks and order recorded in the Pioneer export. Files with missing analysis, ambiguous matches, or unsupported grids may need review. Use an export with one playlist per Pioneer database for the Finder workflow. Multiple single-playlist ZIPs can be checked together. Rekordbox is supported as an export source.

## Local records and verification

The job under `output/playlist-starter` records intake, checks, decisions, and the Traktor installation receipt. An import receipt verifies a saved-collection write. Playback in Traktor remains a separate check. Traktor may analyze or retag tracks later, so reopening a completed batch checks current links and order without treating those changes as a new import.

Run the included tests from an isolated checkout on a mounted volume under `/Volumes` so the fixture audio can exercise real Traktor volume paths.

```sh
scripts/dj_python.sh -m unittest discover -s evals/dj-workflow -p 'test_*.py'
```

The tests build their own fixture collections and audio. The macOS Finder action and production Traktor collection are separate from that suite. Use `python3 scripts/bundle_dj_skills.py` to refresh the packaged skill scripts after editing maintained code in `scripts/`.
