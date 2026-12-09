# Recover the gig rig

The reported failure affected every Static Look and Autoloop tested at the gig. The project files confirm that cues were saved. The available evidence does not identify the exact gig copy or establish what DMX left the show Mac at that event. Use this recovery procedure to isolate the shared failure with two small controls authored in SoundSwitch and applied over a known fixture patch.

## What the saved copies establish

| Copy | Project and venue identity | Bank 2 pad 1 | PiX-M patch |
|---|---|---|---|
| aRRIe 1.0 on the SoundSwitch branch | Same project ID and venue ID as the four rehearsal copies | Reds & Blues 1 | COLORband Pix M USB, 36 channels, U1.257 and U1.293 |
| Bank 2 Warm Up checkpoint | Same IDs, different venue and timeline files | Marigold Wall Skip | Same 36-channel starts |
| Bank 2 choreography and wedding checkpoints | Same IDs, different venue and timeline files | Marigold Wall Exchange | Same 36-channel starts |
| PiX-M 42CH hardware rehearsal checkpoint | Same IDs, different venue and timeline files | Marigold Wall Exchange | COLORband PiX-M, 42 channels, U1.257 and U1.299 |

The two PiX-M profiles and address sets are incompatible with each other on the second bar. That is a concrete pixel-show failure path. The wall and floor patch starts are the same in all five copies, so the PiX-M mismatch leaves the reported failure of those fixtures unexplained. Verify the actual physical model, selected mode and start on each bar before choosing the profile. Keep the existing addresses for the first wall-only test.

The four rehearsal copies have 56 mapped Autoloop pads. They also retain 14 unassigned Autoloop definitions. The project reader now accepts these unassigned definitions while checking for duplicate pad assignments and missing definitions. The sampled Bank 2 timelines in all five copies point to the same venue ID. In the 42-channel rehearsal copy, all 56 assigned files were present, matched that venue ID, and had readable fixture intensity data. An ID match therefore cannot distinguish the gig copy. Readable intensity data establishes saved programming. The replay test still needs to establish what the app sends. Confirm the file path and the pad names shown by SoundSwitch. The archived blender/Art-Net material concerns rehearsal output. The notes do not establish what reached Control One or the fixtures at the gig. [Dropbox rehearsal checkpoints](https://www.dropbox.com/home/Music/SoundSwitch/Rehearsal%20checkpoints)

## Isolate the failure on the show Mac

Work in an app-created copy or import of the gig project. In each step, keep one wall group visible and record a pass or fail before adding more fixtures. Use the same lighting venue and physical output interface throughout the comparison. Save the show computer version, exact project and venue, output route, physical fixture address and mode with the results.

| Test | Set up | If the expected response is absent |
|---|---|---|
| 1. Edit Mode direct fixture | Put one wall PAR at U1.006 in the saved 10-channel mode, attached to the show cable or wireless path. Select it directly in the DMX map. Raise its master and choose red, then blue. | Diagnose the patch and output path first. Check that SoundSwitch sees Control One, the DMX Out connection and universe assignment, fixture mode/address and wireless receiver as applicable. If Art-Net is enabled, confirm the destination goes to the intended receiver. |
| 2. Performance built-in control | With that same responding fixture and venue, clear blackout and latched overrides and bring up the relevant output/group level. Try the built-in White control in Performance Mode, then release it. | Focus on the switch from Edit Mode to the selected Performance venue, level controls and output routing. |
| 3. App-authored Static Look | In SoundSwitch itself, create a temporary **Uplight A Red** look in an empty slot of the copy. Include U1.006, set full master and red, and set fades to zero. Set U1.016 and the rest of the test rig to explicit zero intensity for this exclusive test. Save, quit, reopen and trigger the pad with the mouse first. | If built-in White works, inspect what the app shows in the Static Look settings after reload and the Active Static Looks pane after triggering. Compare with a brand-new project using the same fixture profile if necessary. |
| 4. Previously saved Static Look | On the same project and venue, activate an existing wall look with the mouse and compare the settings, active indication and fixture output immediately against the temporary look. | If the app-authored look passes and the saved one fails, compare inclusion, per-parameter control and the saved project’s pad binding. Rebuild one saved look in the app and repeat the comparison. |
| 5. App-authored Autoloop | With no Static Looks active, use an unscripted test track with a checked BeatGrid. Create one 16-bar **Walls A/B Exchange** in the app. At full master set A red and B blue, then trade colors at a repeatable beat. Save and reopen. Trigger from the app and check two passes, including the seam. | If Static Looks work but the native loop fails, check the DJ link, running playback, track BeatGrid, selected Autoloop bank, repeat/override state, and the saved fixture timelines. |
| 6. Saved Autoloop and Control One | Compare one old wall loop with the new loop on the same track. Once mouse activation passes, trigger the same two pads from Control One and compare the bank, slot and output. | A mouse pass with a controller failure isolates the Control One trigger/bank path. A single known-good native loop with a failing saved loop isolates the project/timeline comparison. |

Repeat a successful Static Look and Autoloop after another close/reopen. Proceed to movers and pixels after the room groups respond. Verify the second wash independently. Inspect live output before relying on any new bank at a gig. [Control One setup](https://support.soundswitch.com/en/support/solutions/articles/69000847093-soundswitch-control-one-setup-guide) · [Performance playback troubleshooting](https://support.soundswitch.com/en/support/solutions/articles/69000863270-soundswitch-performance-mode-autoscript-troubleshooting)

## Identify the gig export

Run this against the extracted project directory to record the exact path, venue fingerprint, patch and pad inventory. It reports any missing assigned timelines or timeline headers with a different first venue ID. It does not change the project. Run it on both exports if two app copies have the same visible name.

```sh
python3 Soundswitch/check_show_project.py "/path/to/gig-copy.ssproj" > gig-project.json
```

## Capture Art-Net from the app

`check_artnet_output.py` is a receiver for the alternative Art-Net test path. It listens on UDP 6454 and sends no DMX. Close any other receiver on that port and have SoundSwitch send locally for this observation, or run it on a rehearsal-network receiver and direct the app there. Keep the Control One physical-output test independent. Restore the original output destination before the physical test. On the network receiver, set `--bind` to its local IP and optionally set `--source-ip` to the show computer.

Launch each observation immediately before triggering the corresponding pad. Select a different output filename for each test. The default Art-Net port-address is zero. Use the observed sender and port-address counts if the app uses another mapping.

```sh
python3 Soundswitch/check_artnet_output.py native-static --seconds 20 --output native-static.json
python3 Soundswitch/check_artnet_output.py native-autoloop --seconds 70 --output native-autoloop.json
```

The receiver distinguishes no frames on the chosen address, frames too short for the expected channels, zero wall masters and positive wall masters. For the simple loop it also checks for both lit red/blue group orders. A positive master with a dark physical fixture narrows the test toward universe mapping, the physical interface, cabling or fixture mode. A working physical fixture on a different output route does not validate Art-Net. The Cloud test of this receiver uses synthetic packets. Actual SoundSwitch and Control One remain the next checkpoint.
