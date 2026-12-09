# Fixture and Static Look evidence

These earlier notes describe group labels and initial recovery. The [project audit](AUDIT.md) contains the decoded address, mode, bank, slot and fixture usage records.

The native venue files contain fixture profile definitions, fixture instances, positions, attribute cues and Static Looks. A profile name shows what is stored in a project. Counts and DMX modes inside these profiles still need to be matched to the active patch and physically deployed fixtures.

## Fixture profiles found

| Manufacturer | Diamond 3.2 | aRRIe 1.0 |
|---|---|---|
| Both Lighting | 6x18W RGBAW UV 6 in1 Battery Wireless Par Light, Cold Sparks Machine, Bee Eye Mover (BO-R740L), BO-Tube 192 360 Pixel Tube, Pixel Bar 5050, Mini Moving Head Beam (BO-LED100), LED 150W Beam Moving Head (BO-MH150), Mini 740 (BO-R740), 100W Beam Moving Head Light (BO-100B), Spot Wash Mover (BO-BSW300) Fixed Color Wheel, 650W Cold Spark Machine (Smoke Button) | Same profiles found |
| American DJ | Vizi Spot 5R (VIZ477), Inno Pocket Spot (revised) | Same profiles found |
| Chauvet | Wash FX2 | Wash FX2 and COLORband Pix M USB |

The wedding notebook describes two wall groups at U1.006 and U1.016, two Wash FX2 floor washes, an inner pair of Innos, an outer pair of Vizis, and two PiX-M bars. It flags that starts 257 and 293 are only 36 channels apart and would overlap if used for two 42-channel personalities. Confirm the selected profile, physical model, channel mode and complete universe occupancy before assigning fixture addresses. [Wedding notebook](https://www.dropbox.com/scl/fi/2zsyuvwjqr56nqw63u7dh)

### Big Rig patch labels

These are the exact address ranges or starts and channel counts shown in the saved venue group labels. The labels describe configuration intent and should be compared against the DMX map.

| Group | Profile | DMX starts or labelled range | Channels per fixture |
|---|---|---|---:|
| S6 | Both Lighting 6x18W RGBWA UV 6in1 Uplight (BO-S601) | 1–60 | 6 |
| 12P | American DJ 12P Hex (HEX120) | 65 | 6 |
| 5P | American DJ 5P Hex (ULT674) | 71, 77 | 6 |
| Colorband H9 | Chauvet COLORband H9 USB | 83, 89 | 6 |
| FX Par9 | Chauvet FX Par 9 | 95, 101, 107, 113 | 6 |
| Wash FX2 | Chauvet Wash FX2 | 129, 137 | 8 |
| PiX M | Chauvet COLORband PiX M USB (v2) | 161, 171 | 10 |
| Laser | Chauvet Scorpion Dual (revised) | 235, 255 | 10 |
| Inno Pocket Spot | American DJ Inno Pocket Spot (INN480) | 193, 202 | 9 |

Big Rig position names include Disco Ball, Stage Left, Stage Right, Dance Floor Centre, DJ Booth, Crossed Over, Down, Stage Center and Cake. Its stored Attribute Cues include Mover - Gobo3 - Slow, Mover - Gobo All - Slow, Pix M - Multi Color, Movers - Gobo 4 - 8, WashFx2 - Chase - MultiColor, and WashFx2 - Chase - Up/Down.

## Static Looks

| Project | Records found | Inventory |
|---|---|---|
| Diamond 3.2 | 128 records, including numeric placeholder names and 28 records with an explicit master intensity table | [Static Looks CSV](configurations/diamond-static-looks.csv) |
| Big Rig | 32 records, including four named looks and 28 unnamed records with stored master intensities | [Static Looks CSV](configurations/big-rig-static-looks.csv) |
| aRRIe 1.0 | 128 named records, all with stored master intensities | [Static Looks CSV](configurations/arrie-static-looks.csv) |

The CSVs preserve binary storage order and specify per-ID master intensities on a 0-to-1 scale. Internal IDs are distinct from DMX addresses. A zero value is explicit in this table. A missing value can still coexist with other programmed parameters. In aRRIe, every successive 32 stored records repeats the same grouping of eight wall, eight floor, eight room, and eight mixed looks. Treat that as the likely bank layout until the SoundSwitch UI confirms the visible order. Verify the Static Look bank and slot directly in the app before relying on controller assignments.

The inventory covers names and master intensity. Color, position, movement, strobe, attribute values, per-parameter Thru, fades and controller assignments still need to be correlated with Edit Mode and playback. The binary snapshots preserve those settings for later inspection.
