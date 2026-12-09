# aRRIe bank contract

SoundSwitch 2.11 desktop provides four Static Look banks of 32 and a separate four Autoloop banks of 32. The saved aRRIe copy contains all 128 Static Look records and 128 assigned Autoloop pads. The Static Look banks are organized by room-lighting purpose. The Autoloop banks are organized by which fixtures participate and how their output changes over time. [Static Look capacity in 2.11](https://support.soundswitch.com/en/support/solutions/articles/69000881393-soundswitch-static-look-improvements-in-2-11) · [Autoloop capacity since 2.9](https://support.soundswitch.com/en/support/solutions/articles/69000858487-soundswitch-autoloop-improvements-in-soundswitch-2-9) · [Saved patches](AUDIT.md)

| Fixture group | Saved aRRIe patch | Role |
|---|---|---|
| Wall A | U1.006, 10 channels | Alternating uplight group A. All units with this address change together. |
| Wall B | U1.016, 10 channels | Alternating uplight group B. All units with this address change together. |
| Floor L / R | Wash FX2 at U1.026 / U1.034, eight channels each | Floor wash pair. Keep these distinct from Wall A/B even when both are used as room washes. |
| Outer movers L / R | Vizi Spot 5R at U1.193 / U1.206, 13 channels each | Outer beam and gobo/prism accents. |
| Inner movers L / R | Inno Pocket Spot at U1.225 / U1.234, nine channels each | Inner beam and gobo accents. |
| Pixel L / R | PiX-M at U1.257 / U1.293 in the saved 36-channel copy | Pixel accents. The 42-channel checkpoint uses U1.257 / U1.299. Confirm the physical mode before programming cell numbers. |
| Additional families | Pixel Bar 5050 at U1.042, tubes at U2.193 / .273 / .353 / .433, other profiles in the fixture inventory | Add as named Bank 4 variations after proving each family separately. |

## Static Look banks

For the aRRIe show, Static Looks are held wall and floor scenes. A short entry or exit fade is part of the transition. While the look is held, its colors and intensities stay put.

| Bank | Fixtures allowed to light | Examples |
|---|---|---|
| **1 · Wall colors** | Wall A and Wall B | Both walls champagne. A amber and B rose. A-only and B-only accents. |
| **2 · Floor washes** | Left and right Wash FX2 | Both floor washes warm white. Left-only, right-only, or a fixed two-color floor. |
| **3 · Walls + Floor** | Wall A/B plus the Wash FX2 pair | Pearl walls with peach floor. Low room wash with a brighter dance floor. |
| **4 · Event holds** | Wall A/B and the Wash FX2 pair as needed | Guest arrival, dinner, toasts, cake cutting, or a steady first-dance wash. |

An exclusive room look explicitly sets the other fixture families' intensities to zero. An intentionally layered room look changes only the named wall or floor parameters and lets the rest of the running show continue. Use the pad label to distinguish those behaviors.

A moving head can technically be used like a fixed spotlight, aimed at one point with a fixed color or gobo. A pixel bar can hold a single color or a fixed cell pattern. Neither is needed in the current aRRIe Static Look layout. SoundSwitch 2.11 also lets a Static Look trigger a continuous moving-head pattern. For this rig, keep head sweeps, pixel chases and PiX-M tilt sequences in the beat-timed programming. Treat any future fixed spotlight or fixed pixel accent as a deliberate scene with a specific use. [2.11 Static Look controls and movement effects](https://support.soundswitch.com/en/support/solutions/articles/69000881393-soundswitch-static-look-improvements-in-2-11)

## Autoloop banks

| Bank | Allowed output | Energy from left to right |
|---|---|---|
| **1 · Uplights** | Wall A/B only. | Held room color → slow A/B exchange → phrase call-and-response → tighter two-group chase. |
| **2 · Walls + Floor** | Wall A/B and either or both Wash FX2s. Include floor-only variations. | Held room wash → slow wall-to-floor handoff → four-group chase → tight wall/floor alternation. |
| **3 · Movers + Room** | Wall A/B, Wash FX2s, and inner or outer movers. Include movers-only and fixed-plus-movers variations. | Fixed aim → slow target changes → staggered inner/outer response → beat accents and faster changes within calibrated positions. |
| **4 · Pixels + Full Rig** | PiX-Ms plus the room and movers as needed. Add separately proven fixture families in named slots. | Slow cell sweep → left/right pixel reply → pixel-to-mover relay → full-rig phrase with an explicit reset. |

Use the four Autoloop columns for held states and slower changes, two-bar changes, bar or beat changes, and the fastest musical subdivisions. For an exclusive loop, program zero intensity for excluded fixtures and check the transition when switching pads. A wall chase travels between A and B while the fixtures share those two addresses. The [recovery procedure](RECOVERY.md) starts with a single wall Static Look and a separate A/B color loop so each playback path has its own known result.

## Where the current project differs

| Current Static Look bank | Wall only | Floor only | Walls + floor | No positive master stored |
|---|---:|---:|---:|---:|
| Bank 1 | 8 | 7 | 16 | 1 |
| Bank 2 | 8 | 7 | 16 | 1 |
| Bank 3 | 8 | 7 | 16 | 1 |
| Bank 4 | 7 | 7 | 16 | 2 |

Every saved Static Look with positive intensity in the current aRRIe copy uses wall uplights, Wash FX2s, or both. No current Static Look stores positive master intensity for the Vizis, Innos or PiX-Ms. Shared fixture references with zero intensity can still intentionally hold another group dark. The current Autoloop bank 1 has **zero** wall-only pads by saved positive intensity. The current **Silk Pinwheel** at 2/9 uses wall uplights and PiX-Ms with explicit zero levels for Wash FX2s and the four wedding moving heads. Under the proposed Autoloop layout that combination belongs in Bank 4.

The [current aRRIe Static Look map](configurations/arrie-static-look-audit.csv) lists the exact fixture addresses targeted by the existing looks. The [current aRRIe Autoloop map](configurations/arrie-autoloop-audit.csv) lists mapped fixture tracks and positive or zero-only stored intensity by pad. Both describe the current project. This contract describes how to author and verify the next saved bank layout.
