# Start page: live board preview

Owner, 18 December 2026: picked "option A, live board preview" from three mock-ups.

## What

From 1100 px wide, the start page has a column on the right (`#hprev`, about 380 to 500 px) with a drawing of the board under the pointer or the keyboard focus. Under the drawing: the board's name and bracketed note, "N parts · M nets", "Source: … · Licence: …" (as links, like the board's own Source panel) and "Open <name> →". Continue sits at the top of that column. The boards stay on the left in their machine rows, with the same cells, tags, tooltips and labels; the board being shown is outlined.

One signal per board is traced in the drawing: a dashed line flows along its tracks out from the pad it starts at, and its other pads pulse. The caption says "Tracing <net>: from <ref> pin <n> to <k> more pads." ("pad" on boards whose pads are numbered in file order).

## Why

The start page lists 29 boards by name only. A drawing shows what each one is before it is opened, and the traced signal shows what the viewer does (follow a signal across the board) without words.

## Design

- **Previews are made at build time** by `tools/preview.py` (called from `tools/build.py`), from each board's exported data: `data/preview/<id>.json` on the site, all of them embedded in the offline file. The site fetches one the first time its board is shown and keeps it; it never loads a whole board on the start page.
- **What is drawn:** the outline, the top and bottom copper tracks and the pads. No pours or polygons and no silkscreen, so the Commodore logos and copyright text that some boards carry in copper or ink stay out. Two more things are left out because some boards store them as tracks:
  - *Hatched fills* (Chris's boards draw a pour as a grid of short lines): a net's lines on one layer at one width, at least 150, at least 94% level or upright and at least a fifth each way.
  - *Copper lettering* (titles, the copyright block, the logo): pieces of track, joined end to end, that touch no pad or via and fit in 10 mm.
  Neither changes the board's data or what the board view shows; they only keep the drawing clean.
- **Geometry** is fitted to 480 px on the long side and rounded to whole pixels. A board taller than it is wide is turned a quarter, so it fills the landscape box (*call*). Tracks are joined into polylines, repeats dropped, straight runs reduced to their ends and then simplified by up to 0.75 px. Widths under 1.5 px are one hairline class. Polylines and pad centres are packed as text, five bits a character (small steps take one character); `web/src/preview.ts` reads them back.
- **Sizes** (18 December 2026): 1.4 MB for all 29, largest 82 kB (ReAmiga 4000CR), smallest 17 kB. The aim was 40 kB; the dense four-layer boards would need a coarser drawing to get there. Gzipped, as the site serves them, the largest is about 40 kB.
- **The traced signal** is chosen at build time by a fixed rule (`pick_trace`, *call*): among nets not in the board's power nets, the net named as a reset (RST or RESET, after any of `_ ~ - /`) with the most pads; if none, the net with the most pads that has at most 40. It starts at the first pad of the part with the most pads on that net. Its route uses all copper layers, joined at shared ends, ordered from the start pad outwards, each polyline carrying its distance from the start so the dashes run as one wave.
- **Colours** come from the theme's board palette, as in the board view: the copper fades under the traced signal, which takes the theme's first signal colour. It redraws on a theme change.
- **Animation** runs only while the start page is showing, the column is visible and the tab is in front; it stops when a board opens. With `prefers-reduced-motion` it is drawn still.
- **Accessibility:** the canvas has `role=img` and a label naming the board and the traced signal. The preview changes on hover and on keyboard focus, never on a timer, and never moves focus.
- **Below 1100 px** the column is hidden and the page is as before (*call*).
- **Checks:** `tests/test_preview.py` (packing, fitting, joining, the trace rule, hatching and lettering left out), `web/src/preview.test.ts` and `home.test.ts` (reading, fitting, captions, the default board), `tests/test_build.py` (a preview per board, embedded offline), and `tools/test_viewer.py` (the drawing is not blank; hovering and focus change it; Open opens the board; one screen at 1280×720 and 1440×900 with and without Continue; offline, no network request; the site fetches previews, never a board; reduced motion draws no frames).
