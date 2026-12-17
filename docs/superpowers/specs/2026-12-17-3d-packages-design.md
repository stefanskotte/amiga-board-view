# Real package shapes in the 3D view

Approved by Stefan on 17 December 2026: real package shapes in 3D, only where the package is certain, built from measurements rather than downloaded models ("B definitely").

## Why
In 3D every part is a grey box of guessed height. A repairer finding U150 or a SIMM socket on the slab wants it to look like the part on the bench: a PLCC with its leads, a DIP with legs, a D-sub shell.

## Rule
A part gets a package shape only when its package is certain:
- from the board file's footprint name (KiCad boards: A2000, A4000, A500+), or
- from a pad pattern that only that package has (below).
Anything else stays the plain box it is today. The 2D board does not change: it keeps each board's own silkscreen.

## Packages and how they are known
| Shape | From a footprint name | From the pads alone |
|---|---|---|
| DIP (and DIP socket) | `DIP-`, `DIP…Socket` | through-hole, two rows, 2.54 mm pitch, rows 7.62, 10.16, 15.24 or 22.86 mm apart, same count per row |
| PLCC | `PLCC-` | surface pads on all four sides, 1.27 mm pitch, 20/28/32/44/52/68/84 pads |
| Two-row SMD (SOIC, SOJ, SSOP, TSOP) | `SOIC`, `SO-`, `SOJ`, `SSOP`, `TSOP` | surface pads in two rows, same count each, pitch 0.5–1.27 mm |
| QFP | `QFP`, `LQFP`, `TQFP` | surface pads on all four sides, pitch 0.4–0.8 mm |
| SOT-23 | `SOT-23` | three surface pads, two on one side, one opposite, about 0.95/1.9 mm apart |
| Radial capacitor | `CP_Radial`, `C_Radial` (diameter from the name) | never |
| Axial (resistor, diode) | `R_Axial`, `D_DO-`, … | never |
| Crystal HC-49 | `HC49`, `Crystal` | never |
| D-sub | `DSUB`, `D-Sub` | never (pin pattern shared with others) |
| SIMM socket | `SIMM` | through-hole, one row of 72 or 30 pins at 1.27 mm |

## How it is drawn
- The converters add the package kind to each part's body (`body[8]`, a short string such as `dip`, `plcc`, `so`, `qfp`, `sot23`, `radial`, `axial`, `xtal`, `dsub`, `simm`; missing = plain box). One shared, tested Python function decides it.
- The viewer builds the shapes from the part's own pads, so every pin count and size fits: the body between the pad rows, a lead at every pad (DIP legs, J-leads for PLCC, flat feet for surface packages), cylinders for radial and axial parts.
- Colours, highlights, picking and build mode work as they do for boxes. Shapes are instanced so large boards stay fast.
- Heights stay estimates and the viewer keeps saying so.

## Not doing
Downloaded models (KiCad, EasyEDA); odd connectors without a certain pattern; changes to 2D.
