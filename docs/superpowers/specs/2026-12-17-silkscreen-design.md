# Silkscreen

## Why
A repairer compares the screen with the board on the bench. The printed silkscreen (reference numbers, text, logos, pin 1 marks, part outlines as printed) is what makes the two easy to match. Asked for by the ReA4091's designer (17 December 2026); Stefan: "yes, use the Gerbers, silkscreen on by default".

## Goals
- Every board whose sources include a printed silkscreen shows it, top and bottom, in 2D and 3D.
- What is drawn is what was manufactured: taken from the silkscreen Gerbers (or Chris's own SST/SSB layers), never redrawn from design-file text.
- A Silkscreen switch under Layers, on when a board opens.

## Non-goals
- Rendering text from KiCad or Sprint-Layout fonts.
- Silkscreen for boards with no Gerbers (the A500+ for now): it says "no silkscreen in the source data".
- Solder mask, paste or drill pictures.

## Anti-goals
- A silkscreen that is shifted, mirrored or from another revision, drawn as if it matched. A mis-aligned silkscreen is worse than none; the build stops instead.

## Approaches
- **A. Gerbers and Chris's layers (chosen by Stefan).** Exactly as printed; the Gerber reader (`tools/gerber.py`) and pad-vote alignment exist.
- B. Design files: needs each program's font; close is not good enough when people compare with the board. Dropped.

## Sources, per board
| Boards | Silkscreen | Aligned by |
|---|---|---|
| ReAmiga 1200 Rev 1.0 to 1.7, ReAmiga 4000CR, ReCD32, A3000 Rev 9.4, A1200 clone | `*_silkscreen_top.gto` / `_bottom.gbo` beside the copper Gerbers already listed | the offset the copper already uses |
| Chris's boards (A500 Rev 8A, A600, A1200 1D.1 and 2B, A4000 Rev B and Rev 2, A4000T, CD32 Rev 3 and 4.1, A2386) | `layers/SST.json`, `SSB.json` (the A500 and A2386 have no SSB: top only) | the shift the copper already uses |
| A2000 (rhaamo) | `gerbers/amiga2000-F_SilkS.gbr`, `B_SilkS` | top copper Gerber of the same set, by pad vote |
| A4000 Rev B (Acill/scratje) | `Gerbers-JLCPCB/…NewSilk….zip`: `Gerber_TopSilkscreenLayer.GTO`, `…Bottom….GBO` | its `Gerber_TopLayer.GTL` |
| ReA4091 Rev 3, Rev 4, Mini | `production/<rev>/<rev>_Gerber.zip` | its top copper |
| A4092 Rev C | `Gerbers/REV-C/A4092.zip` | its top copper |
| A4770 Cheetah | `Gerbers/PROTO/A4770.zip` | its top copper |
| A500+ | none | — |

## How (decided)
- **Manifest:** an optional `silk` in `board.yaml`: `{top: path, bottom: path, copper: path}` under the layout's source; a path may name a member inside a zip as `file.zip:member`. Sprint and amigapcb boards need no `silk` field: their readers find the files next to what they already read. `copper` is the top copper Gerber of the same set, used only to line the set up.
- **Alignment:** pad vote as `sprint_board._align`: the board's top surface and through-hole pad centres against the copper Gerber's flashes. Fewer than half the pads within 0.05 mm stops the build with the board named. Gerbers are y up; the board data is y down: flip. The bottom silkscreen Gerber is in the same, unmirrored frame.
- **Data:** each board's JSON gets `silk: [top, bottom]`, each a list of items `[w, x0, y0, x1, y1, …]` in board units (0.01 mm): `w > 0` a stroked polyline of that width, `w == 0` a filled outline (regions and flashed rectangles); a round flash is a zero-length stroke of its diameter. Clear (LPC) parts of a silkscreen are dropped and counted; a board with any gets a note in the build output (none expected).
- **Size:** polylines simplified (Douglas–Peucker, 0.01 mm tolerance; well under a silkscreen line's 0.12 mm or more), consecutive strokes of one width joined. The build prints the silkscreen size per board; target under 1.5 MB per board before compression.
- **Check:** the silkscreen's box must lie within the board outline's box grown by 3 mm, or the build stops (a wrong unit, offset or mirror shows up here).
- **Viewer, 2D:** drawn after copper and pours, before highlights, labels, notes and the star; colour a theme token `--silk` (near white on dark themes, dark grey on light ones). The far side's silkscreen is drawn faint, like its copper, and only when Other side is on.
- **Viewer, 3D:** the face pictures already come from the 2D paint, so the silkscreen is on them; with Layers apart it is only on the outer faces.
- **Layers menu:** a new switch "Silkscreen" (on). On a board that has a silkscreen, "Outlines" (the footprint outlines, which are part of it) starts off; on one without, Outlines starts on and the Silkscreen switch is disabled with the note "no silkscreen in the source data".
- **Credit:** the board's info names where its silkscreen comes from (file and source), as for copper.

## Left to the builder
- How strokes are batched into Path2D for speed (one path per width is fine).
- The exact `--silk` colours per theme, if they read well on every theme.
- Where the per-board size line is printed.

## Tests
- `tools/silk.py` units: zip member paths, y flip, simplification keeps end points, a flash becomes the right item, the box check fails for a shifted set, alignment fails for another revision.
- Every board in the table has a silkscreen after `convert.py`; the A500+ has none.
- Browser: the Silkscreen switch is on at open and changes the picture; Outlines starts off on a board with a silkscreen and on on the A500+.
