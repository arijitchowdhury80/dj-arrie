# SoundSwitch project audit

The audit reads the SoundSwitch 2.11.1 snapshots saved on this branch. The [snapshot index](README.md#project-audit) identifies the exact Dropbox copies. All addresses below are one-based. These are saved patch entries. Multiple wireless devices set to the same start address share one patch entry.

| Project | Saved fixture entries | Static Look bank and slot | Autoloop bank and slot |
|---|---|---|---|
| Diamond 3.2 | [29 fixtures with address and mode](configurations/diamond-fixtures.csv) | [128 records and fixture usage](configurations/diamond-static-look-audit.csv) | [32 slots and fixture usage](configurations/diamond-autoloop-audit.csv) |
| Big Rig | [18 fixtures with address and mode](configurations/big-rig-fixtures.csv) | [32 records and fixture usage](configurations/big-rig-static-look-audit.csv) | [32 slots and fixture usage](configurations/big-rig-autoloop-audit.csv) |
| aRRIe 1.0 | [31 fixtures with address and mode](configurations/arrie-fixtures.csv) | [128 records and fixture usage](configurations/arrie-static-look-audit.csv) | [128 slots and fixture usage](configurations/arrie-autoloop-audit.csv) |

## Patch findings

- **Big Rig** saves the two Scorpion Dual fixtures at **U1.225 and U1.235**, both in 10-channel Mode 1. The old Laser group label gives 235 and 255. The BO-S601 group label refers to 1–60, but the selected snapshot contains a single BO-S601 patch entry at U1.001 in six-channel Mode 1. The file alone cannot provide a count of separately addressed or cloned uplights beyond that entry.
- **Diamond 3.2 and aRRIe 1.0** share 29 identical physical patch entries. Their wall groups use U1.006 and U1.016 in 10-channel Mode 1. The two Wash FX2s use U1.026 and U1.034 in eight-channel Mode 1. The Vizis use U1.193 and U1.206 in 13-channel Extended Mode. The Innos use U1.225 and U1.234 in nine-channel Mode 1. Both have four 80-channel tubes across U2.193–512.
- **aRRIe 1.0** adds two Chauvet COLORband PiX M USB bars at **U1.257 and U1.293**, both in **36 Channel Mode**. The saved intervals are 257–292 and 293–328. No address overlap was found in any of the three saved patches. Simply changing both aRRIe bars to 42 channels at those starts would overlap by six channels.

The fixture CSV includes manufacturer, profile, selected mode, footprint, start, end and internal ID. Multi-cell devices appear once in the DMX patch. Their internal IDs list the individual cells or subfixtures attached to that address. `stored_patch_flag` preserves a raw Boolean whose UI meaning has not been verified.

## Reading the Static Look audit

Bank and slot follow the 32-record legacy bank and, where present, the 96-record extension. Diamond and aRRIe each contain one extension settings record for every slot. Big Rig contains only the first 32 stored records. A blank name in Big Rig can still have saved settings. Diamond has 31 records with parameters, plus numeric placeholders. The aRRIe banks each store eight wall, eight floor, eight room and eight mixed looks in that order. The separate [master-intensity extracts](configurations/) preserve the per-ID scalar levels.

`explicit_fixtures` includes saved intensity, strobe, color, position and attribute references. `positive_intensity_fixtures` and `zero_intensity_fixtures` identify programmed master levels. A multi-cell fixture can appear in both when different cells receive different levels. A fixture absent from those two columns can still be targeted by a color, position or attribute setting, and fixtures outside the look can follow the show underneath.

All aRRIe Static Look references were resolved against its patch and group records. Diamond has 26 records and Big Rig has 32 records containing IDs absent from the selected snapshot’s current fixture and lane mapping. Those IDs are retained under `unmatched_fixture_ids`. For example, the unnamed Big Rig looks still carry references 9–13. The audit does not assign those IDs to fixtures by name similarity.

## Reading the Autoloop audit

Bank names and pad numbers come from the ordered Autoloop bank maps. Every listed timeline was present and its venue identifier matched the audited snapshot. Read the fixture columns together.

- **Fixtures with positive saved intensity** had a nonzero value at some point on at least one saved lane or its inherited group or master intensity. **Fixtures with only zero saved intensity** had resolved zero intensity on all of their mapped lanes. **Fixtures without resolved intensity** had at least one lane without a decoded level source and no resolved positive level.
- **Explicit fixture tracks** and **explicit group tracks** identify where the timeline programs a mapped control lane or group. A programmed track can be a blackout or control position or attributes. Group ownership comes from the venue’s saved list of member lanes.
- **Matching fixture IDs without a saved lane** preserves possible matches when a loop’s track ID equals a logical fixture ID but the venue contains no matching named timeline lane. **Unmatched programmed track IDs** have neither match. These columns expose legacy programming that cannot be assigned confidently to a current fixture.
- For intensity fallback, the audit reads the fixture lane first, then its group and then the Master Track. It checks whether an envelope contains a positive sample. It does not resolve all interval-by-interval takeovers, shutter states, attribute effects, fixture availability, fixture-level master dimmers or actual Art-Net output.

For example, **Silk Pinwheel** at aRRIe Warm Up **2/9** has positive stored intensity on the wall groups and the two PiX-Ms, with zero-only levels on the floor washes, Vizis and Innos. **Prism of Petals** at Special **4/26** contains positive levels on all four of those families during its programmed passages. In Big Rig, **Pink - Pulse** at Dance Music **1/2** carries its measured intensity signal on the Master Track. The resulting patch-wide potential is distinct from a list of individually programmed fixture lanes.

## Reproduce the inventory

From the repository root, run `python -B Soundswitch/audit_projects.py`. The generator validates the fixture directory, fixture group membership counts, Static Look record boundaries, Autoloop lane counts and venue identity. Match the project selector and DMX map on the show Mac before treating the saved patches as the physical rig. Use live playback or an Art-Net capture to verify audible-track timing, the fixtures that emit light, and any unmatched legacy references.
