# SoundSwitch show development

The SoundSwitch knowledge base is in Dropbox at `/Volumes/Data/Dropbox/AI-Development/Personal/DJ-aRRIe/Knowledge/SoundSwitch`. The [24-lesson tutorial study and verification record](https://www.dropbox.com/scl/fi/cfbasyhr73mohvrieqqsk) documents 16 complete archive recordings, six recovered caption tracks with storyboard samples, one lesson with captions for the opening and recorded footage thereafter, and one sampled playback demo. It also records what could be verified for the three short clips in the later playlists. The [wedding lighting notebook](https://www.dropbox.com/scl/fi/2zsyuvwjqr56nqw63u7dh), [2.11 operator guide](https://www.dropbox.com/scl/fi/mwbmf4zzr648f5bs88q6w), and [tutorial register](https://www.dropbox.com/scl/fi/tonxrxr43rv7mxwu54xpb) are in the same folder. The [four-playlist video register](https://www.dropbox.com/scl/fi/uqkgd3jjhg4xq6sdabjot) gives all 37 playlist positions and 35 distinct video IDs. The [21 playlist additions study](https://www.dropbox.com/scl/fi/4i3hxb2hie62co6aa2fk0) records timestamped findings for 17 captioned tutorials and evidence status for the four other entries. The [Control One playlist study and show verification](https://www.dropbox.com/scl/fi/rcos5gph83sbnhhksmc2e) records all five playlist positions, the operating procedures, and the end-to-end rehearsal checks for the aRRIe rig. The [tutorial footage record](https://www.dropbox.com/scl/fi/c017fprvk2wutxn12e0df) now includes a timestamped picture check for every public source. The local Chrome pass sampled the 32 outstanding public sources. Continuous screening remains open and the two private entries were skipped. The repo’s `Soundswitch` directory contains the project audit and simulator check.

## Project audit

| Dropbox project under /Music/SoundSwitch | Saved Autoloop maps | Pad order |
|---|---|---|
| Diamond 3.2 [IMPORTED 26.11.21-16h19m12].ssproj | Chill, Warm Up, Primetime, Special. Eight saved pads per bank. | [CSV](configurations/diamond-autoloops.csv) |
| Big Rig [IMPORTED 24.12.17-23h37m23].ssproj | Dance Music, Upbeat, Hip Hop / R&B, Chill. Eight saved pads per bank. | [CSV](configurations/big-rig-autoloops.csv) |
| aRRIe 1.0.ssproj | Chill, Warm Up, Primetime, Special. 32 saved pads per bank. | [CSV](configurations/arrie-autoloops.csv) |

Diamond 3.2 and Big Rig use the newest dated imports found in the folder. Verify these against the project selector on the show Mac. The three GitHub snapshots were saved with SoundSwitch 2.11.1. The Mac now has 2.11.2. The current Diamond and aRRIe configuration files match their branch snapshots byte for byte. Big Rig’s venue, bank map and Autoloop timelines match, while its project header version and one recordable settings file differ. The first eight slots of each aRRIe bank match the Diamond legacy bank map. That establishes shared names and order. Compare timeline contents separately because aRRIe can revise the events under the same pad name.

The inventory reads bank order from the ordered ID arrays in the binary maps. In aRRIe, the extended map establishes the combined bank order. The legacy map supplies the first 32 named records, and the extended file supplies 96 additional records. `read_autoloops.py` produces the CSVs from those files. The bank number and pad are one-based. The filename column identifies the saved timeline.

The [project audit](AUDIT.md) links the complete saved patch, modes, bank and slot inventories, and decoded fixture usage for each project. The [earlier venue notes](venue-evidence.md) record the original group labels and cue references.

## Programming and rehearsal

- [Gig failure recovery](RECOVERY.md) compares the rehearsal and baseline copies and isolates the DMX, Static Look, Autoloop and Control One paths.
- [aRRIe fixture and energy bank contract](BANKS.md) specifies what can light in each bank and how to increase energy from left to right.

- [SoundSwitch 2.11 operator notes](operator-notes.md) cover creating Static Looks, manual Autoloops, Autoscripting loops and tracks, position cues, attributes, and Control One behavior.
- [BlenderDMX rehearsal](simulation.md) records the installed simulator, the tested Art-Net path, and what to compare once SoundSwitch is sending the actual show.

The [native snapshots](native/) contain the project header, venue, bank maps, saved Autoloop timelines and recordable settings from the selected copies. Track maps, redundant venue backups and the DJ media library stay at the Dropbox source. These are configuration snapshots. Use the original project or a full SoundSwitch export when testing track-associated scripts.

## Show verification workflow

```mermaid
flowchart LR
    A["Dropbox show project"] --> B["Read saved patch and banks with audit_projects.py"]
    A --> C["Open a separate rehearsal copy in SoundSwitch"]
    B --> D["Review the fixture and pad maps"]
    C --> E["Save and reload a look, a loop and a track script"]
    E --> F["Observe SoundSwitch Art-Net in BlenderDMX"]
    F --> G["Repeat from Control One on the physical rig"]
```

On December 9, the aRRIe rehearsal copy opened on the Mac as the Diamond 3.2 venue. The editor displayed Wedding Moments, Ballroom Palettes, Garden Party and Afterglow as its Static Look banks. An existing look entered the Active Static Looks list and cleared from it. The app reported its hardware interface disconnected. The native authoring, actual Art-Net show output and physical rig steps in the workflow still need verification.
