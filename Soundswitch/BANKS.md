# aRRIe bank contract

Use the same fixture-family contract for Static Looks and Autoloops. Banks select which rig is allowed to light. The 32-pad matrix runs from lower to higher energy across its four columns, with eight pads per column. Within a family, a single fixture or subset can be the feature. The plan below assumes the aRRIe patch on the SoundSwitch branch. [Saved patches](AUDIT.md)

| Fixture group | Saved aRRIe patch | Role |
|---|---|---|
| Wall A | U1.006, 10 channels | Alternating uplight group A. All units with this address change together. |
| Wall B | U1.016, 10 channels | Alternating uplight group B. All units with this address change together. |
| Floor L / R | Wash FX2 at U1.026 / U1.034, eight channels each | Floor wash pair. Keep these distinct from Wall A/B even when both are used as room washes. |
| Outer movers L / R | Vizi Spot 5R at U1.193 / U1.206, 13 channels each | Outer beam and gobo/prism accents. |
| Inner movers L / R | Inno Pocket Spot at U1.225 / U1.234, nine channels each | Inner beam and gobo accents. |
| Pixel L / R | PiX-M at U1.257 / U1.293 in the saved 36-channel copy | Pixel accents. The 42-channel checkpoint uses U1.257 / U1.299. Confirm the physical mode before programming cell numbers. |
| Additional families | Pixel Bar 5050 at U1.042, tubes at U2.193 / .273 / .353 / .433, other profiles in the fixture inventory | Add as named Bank 4 variations after proving each family separately. |

| Bank | Allowed output | Static Look examples | Autoloop progression from left to right |
|---|---|---|---|
| **1 · Uplights** | Wall A/B only. Floor, movers, pixels and other families are held dark. | Wall A only, Wall B only, both in one color, split colors. | Held single color → slow A/B color exchange → phrase-length call-and-response → tighter two-group chase. |
| **2 · Walls + Floor** | Wall A/B and either or both Wash FX2s. Include dedicated floor-only alternatives. Movers, pixels and other families are held dark. | Walls with a floor bed, floor only, left/right floor, opposing wall/floor colors. | Held room wash → slow wall-to-floor handoff → four-group chase → tight wall/floor alternation. |
| **3 · Movers + Room** | Wall A/B, Wash FX2s and inner/outer movers. Include movers-only and fixed-plus-movers alternatives. Pixels and other families are held dark. | High-wall aim with room wash, inner-only gobo, outer-only gobo, four-head portrait. | Fixed aim → slow target changes → staggered inner/outer response → beat accents and faster changes within calibrated positions. |
| **4 · Pixels + Full Rig** | Banks 1–3 fixture families, plus the PiX-M pair. Add separately proven fixture families in named slots. | Pixel-only color, pixel accents with floor wash, full-rig palette, one additional-family feature. | Slow cell sweep → left/right pixel reply → pixel-to-mover relay → full-rig phrase with an explicit reset. |

For an exclusive Static Look, define intensity explicitly for every family present in the show. A family held dark gets zero. If a look intentionally layers over current playback, mark it as a layer on the pad sheet and state which parameters it leaves on Thru. For an exclusive Autoloop, program zero for excluded families and confirm the state on the beat before and after switching pads. A wall chase can only move between A and B while the fixtures share those two addresses.

Use column 1 for held states and changes at four bars or slower, column 2 for two-bar changes, column 3 for bar or beat changes, and column 4 for the fastest deliberate subdivisions. These are programming targets for the first bank build. Energy comes from timing, contrast and the amount of motion. Keep the first rehearsal on one bank, with a saved wall look and an A/B loop as described in the [recovery procedure](RECOVERY.md).

## Where the current project differs

| Current Static Look bank | Wall only | Floor only | Walls + floor | No positive master stored |
|---|---:|---:|---:|---:|
| Bank 1 | 8 | 7 | 16 | 1 |
| Bank 2 | 8 | 7 | 16 | 1 |
| Bank 3 | 8 | 7 | 16 | 1 |
| Bank 4 | 7 | 7 | 16 | 2 |

Every saved Static Look with positive intensity in the current aRRIe copy uses wall uplights, Wash FX2s, or both. No current Static Look stores positive master intensity for the Vizis, Innos or PiX-Ms. Shared fixture references with zero intensity can still intentionally hold another group dark. The current Autoloop bank 1 has **zero** wall-only pads by saved positive intensity. The current **Silk Pinwheel** at 2/9 uses wall uplights and PiX-Ms with explicit zero levels for Wash FX2s and the four wedding moving heads. Under the new fixture contract that combination belongs in Bank 4.

The [current aRRIe Static Look map](configurations/arrie-static-look-audit.csv) lists the exact fixture addresses targeted by the existing looks. The [current aRRIe Autoloop map](configurations/arrie-autoloop-audit.csv) lists mapped fixture tracks and positive or zero-only stored intensity by pad. Both describe the current project. This contract describes how to author and verify the next saved bank layout.
