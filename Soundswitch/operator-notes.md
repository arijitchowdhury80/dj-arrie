# SoundSwitch 2.11 operator notes

The three audited project headers report 2.11.1. These procedures combine vendor documentation and the existing study notebook. Keep the first native edits on a copied project so the baseline remains available for comparison.

## Static Looks

For the aRRIe banks, use Static Looks for held uplight and Wash FX2 scenes. Keep beat-timed mover sweeps and pixel chases in Autoloops or track scripts. The steps below explain the available editor controls. The [aRRIe bank contract](BANKS.md) defines which controls apply to the show.

1. In Edit Mode, open Static Looks, choose a bank and an empty slot, and name the look for its role in the show.
2. Include every fixture the look should control. Explicitly set intensity to zero for an included fixture that must go dark. An excluded fixture can continue playing the underlying script or Autoloop.
3. In 2.11, use **Thru** for any parameter the look should leave under existing playback control. A room wash can own the uplights' color and intensity while leaving the movers' position and gobo alone. An uplight-only look needs an explicit dark state for other groups if the underlying show is allowed to keep running.
4. Set fade-in and fade-out independently. Intensity, color and position fade. Strobe, attributes and movement effects switch immediately. Check transitions with the actual playback underneath.
5. Trigger two looks that share a fixture, then check the Active Static Looks pane. The most recently triggered look takes priority for any overlapping parameter it defines. Check one pair with disjoint parameters, one collision, and release back to the underlying script. Use the pane to reorder, mute, deactivate or clear the looks.

Version 2.11 supports 128 Static Looks across four renameable banks, adds copying and dragging between banks, allows per-fixture movement effects within a Static Look, and shows active-look feedback on Control One. Confirm the installed Engine DJ version separately for Engine Lighting. The 2.11 release documentation says the new Static Look behavior was unavailable on Engine Lighting at launch. [Static Looks explained](https://support.soundswitch.com/en/support/solutions/articles/69000863339-soundswitch-static-looks-explained) · [2.11 Static Look changes](https://support.soundswitch.com/en/support/solutions/articles/69000881393-soundswitch-static-look-improvements-in-2-11)

## Autoloops and movement

1. Choose a bank and free slot in Edit Mode. Set the phrase length. The general Autoloop guide lists 8, 16, 32, 64 and 128 bars. The AutoScript Autoloops guide lists 16, 32, 64 and 128 for its workflow. These projects contain saved 8-bar timelines. Verify the currently available lengths in the new-slot dialog. [General Autoloop guide](https://support.soundswitch.com/en/support/solutions/articles/69000847100-soundswitch-autoloops-explained) · [AutoScript Autoloops guide](https://support.soundswitch.com/en/support/solutions/articles/69000844240-soundswitch-how-to-autoscript-autoloops)
2. In the BeatGrid, set intensity, color and strobe on the participating control tracks. Select the required time span and fixture tracks before applying an effect. Check the chase order against the actual fixture order in the room.
3. Create reusable **Position Cues** for pan and tilt targets. Place position overrides on the relevant fixtures' position tracks to establish the opening pose, departure, hold, and return. Use a movement effect for a pattern around an aim point or a sequence of positions for a deliberate path. Validate lit motion across the full path and over the last-to-first seam.
4. Create **Attribute Cues** for fixture-specific functions such as gobo, prism, focus or zoom. Use the manual for the selected fixture personality to interpret values. Include explicit releases such as open gobo and prism out where the next phrase depends on them. Changes to a saved Attribute Cue can propagate to every script and Autoloop that references it.
5. Save, reopen the copied project, trigger the slot in Performance Mode and watch two consecutive passes. Check fixture isolation and the state immediately before and after switching pads. Inspect gobo, prism, dimmer and movement separately where possible.

Since 2.9, a project can use 32 Autoloops per bank, arrange loops by dragging, and duplicate via the context menu. Selecting an Autoloop during a scripted track can play it for its duration and then return to the track. Autoloop Override changes the scripted playback behavior, and the preferences offer infinite or track-duration repeat. A long press selects an exclusive bank. Control One reports the selected bank in white, the playing bank with pulsing blue, and an exclusive bank with pulsing red. Shift plus a bank button exits exclusive mode. [2.9 Autoloop changes](https://support.soundswitch.com/en/support/solutions/articles/69000858487-soundswitch-autoloop-improvements-in-soundswitch-2-9) · [Effects Generator](https://support.soundswitch.com/en/support/solutions/articles/69000847595-soundswitch-utilizing-the-effects-generator) · [Attribute Cues](https://support.soundswitch.com/en/support/solutions/articles/69000828942-controlling-gobo-prism-more-with-attribute-cues)

## Autoscript a loop or track

For an Autoloop, select the new or copied loop in Edit Mode, choose **Auto**, select the preset, choose and order the Position and Attribute Cues, then apply. Toggle movement effects off for a fixed aim. Assign fixture categories deliberately so the generator can vary wash and mover roles. Inspect the generated fixture tracks and edit the seam, opening pose and effect releases by hand.

For a track, use the supported DJ library or track input, verify its BeatGrid, generate a script, and confirm that the saved script loads and follows the track in Performance Mode. Check a drop, a breakdown, and departure from a temporary Autoloop. SoundSwitch 2.11 adds direct Rekordbox support and PRO DJ LINK Bridge integration with supported AlphaTheta and Pioneer DJ gear. Version 2.10 moved activation to the inMusic Profile system. [Autoscript Autoloops](https://support.soundswitch.com/en/support/solutions/articles/69000844240-soundswitch-how-to-autoscript-autoloops) · [2.11 release](https://support.soundswitch.com/en/support/solutions/articles/69000881390-soundswitch-what-s-new-in-soundswitch-2-11) · [Rekordbox setup](https://support.soundswitch.com/en/support/solutions/articles/69000881391-soundswitch-getting-started-with-rekordbox) · [2.10 release](https://support.soundswitch.com/en/support/solutions/articles/69000869542-soundswitch-what-s-new-in-soundswitch-2-10-)

## First fixture combinations to rehearse

| Show | Intended output | Pass condition |
|---|---|---|
| Uplights only | Warm wall wash with a slow two-group exchange | Wall groups follow the look. Movers, floor washes and bars stay dark throughout. |
| Uplights and movers | Steady wall color with high-wall mover accents | Uplights stay steady while the movers hit their targets and release the gobo before the next phrase. |
| Movers only | A position and gobo sequence over a dark room | Both wall groups and unrelated fixtures remain dark. Pan and tilt stay in the intended area through the loop seam. |
| Fixed fixtures and movers | Fixed floor wash and mover accents in alternating phrases | Each family enters on the intended beat. Transitions preserve the intended intensity and aim. |

The hardware pass requires the show computer, the actual project, and Control One. Test pad and bank selection, active-look indicators, exclusivity, scripted-track override, repeat, and recovery to regular playback. [Control One setup guide](https://support.soundswitch.com/en/support/solutions/articles/69000847093-soundswitch-control-one-setup-guide)
