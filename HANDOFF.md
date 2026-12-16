# Handoff

## Background
amigapcb.org (Amiga PCB Explorer by Chris / Scrat) was retired on 15 December 2026. Amiga Board View is an open replacement, built only from openly licensed sources, with AmigaWiki schematics alongside. The plan and its reasons are in `docs/superpowers/specs/2026-12-15-amiga-board-explorer-design.md`.

Chris's farewell notice says the raw board data was never meant to be public and asks people to respect that. So nothing here was taken from his site, from beavertail.co.uk or from github.com/benur75/Amiga-PCB-explorer-Custom. One source, scratje/a4000, does originate from amigapcb.org, but its README says it was released under GPL v3 or later.

## Live
- Site: https://amiga-board-view.vercel.app (Vercel team "Stefan Skotte's projects", project `amiga-board-view`).
- Repo: https://github.com/stefanskotte/amiga-board-view (public, GPL-3.0-or-later code).
- Deploys: GitHub Actions (`.github/workflows/ci.yml`) fetches the pinned sources, converts, builds and runs every check. Pushes to `main` go to production; pull requests from this repo get a preview link as a comment. Fork pull requests are checked but not deployed. Secrets: `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`.
- Milestone 1 (foundation) done on 15 December 2026.
- Milestone 2 (the new viewer at parity, plus the UX review's fixes) done on 16 December 2026; pinch-zoom checked by hand on a real device.
- Next: milestone 3, the star view. The order in the spec's section 10 stays (Stefan, 16 December 2026): star view, then schematics side by side, then the 3D view (milestone 5, which is required, with the FlexBV stack-up idea in the backlog).

## State
Working: the site (`dist/index.html`, which loads `dist/data/<id>.json` per board) and the offline file `dist/Amiga-Board-View.html` (every board embedded), with three boards. The viewer is a Vite + TypeScript app in `web/src/`: pure logic (`model`, `view`, `hit`, `search`, `url`, `data`) with unit tests, plus `render`, `panel` and `main`. Each board is described by `boards/<id>/board.yaml`.

| id | Board | Source in `sources/` | Licence |
|---|---|---|---|
| a4000 | A4000 Rev B | Acill_A4000RevB (layout, parts list), scratje_a4000 (pad sizes and sides) | GPL-3.0 |
| a500p | A500+, remake of Rev 8A.1 | SukkoPera_Raemixx500 | CC BY-NC-SA 4.0 |
| a2000 | A2000 Rev 6.2, remake | rhaamo_a2000 | CC0 |

Licences differ per board. The site and the offline file are aggregates: each board keeps its own licence and notice, and no board's data is relicensed. The code is GPL-3.0-or-later.

Viewer: pan, zoom (a mouse-wheel notch is eased; trackpads pass straight through), pinch, top/bottom flip, layer toggles, search by part, value or signal, up to 8 highlighted signals with pin lists. Star view (`web/src/star.ts`): an open part draws lines to every part sharing a net, weighted by count, dashed to the far side; power and ground (`power_nets` in each `board.yaml`, named by hand) are left out unless included; a chosen pin narrows it to that net; pins with no net are counted, never drawn. `test_viewer.py` checks every part's star on every board against its own computation from the data. 3D view (`web/src/three3d.ts`, pure helpers in `board3d.ts`, three.js MIT): each part carries a 6th element `body = [x0, y0, x1, y1, x2, y2, height, class]`, three corners of a box (c3 = c0 + c2 - c1) and the height in 0.01 mm, written by `tools/convert.py` from the footprint's silkscreen (or its pads) in footprint coordinates. Heights are always estimates from `tools/heights.py` (footprint name, reference prefix, pad layout; the A4000's footprints are anonymous `PACKAGE_nnnn`), and the pane says so. Each face is the 2D `paint()` drawn into a canvas texture up to 4096 px on the long side, redrawn when the signals change; clicks are raycast to the face and handed to `hitPad`, so 2D and 3D pick the same pad. Layers apart (`paintLayer`) draws each copper layer on its own sheet and the followed signals' vias and through-hole pins as posts. A four-layer board's inner layer with no copper in the data (A4000 inner 2, the ground and +5V planes) still gets a sheet: its outline and the words "not in the source data". Part references float over the boxes when Labels is on. Phones get 2048 px textures; a lost WebGL context goes back to 2D with a message. Turns are tracked as a target angle, so quick presses add up. No WebGL: a message, 2D stays. Not done: KiCad 3D models (GLB) per board, measured heights, part boxes in the stack-up. Port pinouts (`tools/pinouts.py`, viewer `web/src/ports.ts`): `pinouts/<port>.yaml` holds a connector (`dsub` with pins and gender as found on the machine; `pads`, drawn from the board's own pad positions; or `table` with `why`) and its pins (`signal`, `NC`, or `null` with `why`; `desc`; `src`; `nets`, the board net names that count as a match, wildcards allowed, compared without sheet path, `~`, `_`, a trailing `*` or case; `models: {a500|a2000|a4000: {...}}` overrides). `boards/<id>/pinouts.yaml` has `model`, `ports` (ref to port, optional `name`, `checked`: what it was compared with by hand) and `known` (`CN300.9` or `CN900.3-18`: why the board differs). Status per pin: agree, differ, noname (auto names `Net-(…)`, `N$…`), open (no net), nopad, nc, unknown. `export_data.py` fails on a differ/open/nopad with no `known` note, and on a note with nothing to explain. D-sub faces: male, pin 1 top left looking in; a female socket is the mirror; from behind mirrors again; the label always says which.

Schematics (`schematics.yaml`, `tools/fetch_schematics.py`, `tools/schematics.py`, `web/src/schem.ts`, `schemui.ts`): the AmigaWiki PDFs are downloaded at a pinned SHA-256 (a copy in the ignored `schematics/` folder is used when it matches), published unchanged as `data/sch/<id>.pdf` and drawn in the browser with pdf.js (copied from `node_modules` into `pdfjs/` at build, loaded only when a sheet is opened). `pdftotext -bbox` (Poppler) gives the word index `data/sch/<id>.json`. SVG conversion was tried first and dropped: about 270 MB, over Vercel's 100 MB CLI upload limit on Hobby. A board links its set with `schematic: {set, same_revision, note}`; another revision makes every highlight possible and shows the note. Matching rules are in `schem.ts` and its tests. Not done yet from spec 8.4: parts lists with values from every PDF, scans (OCR), a reference mapping for renumbered boards. The offline file has no schematics (size) and says so.

Bench notes (`web/src/notes.ts`, `notesui.ts`): notes on a pin, a part or a board spot, in named overlays kept in localStorage per board (`abv-notes:<id>`); export and import as `.notes.json` (an overlay coming back merges, newer edit wins; another board's file is refused); never in links, never mixed with board data. Keys: `f` flips, `0` fits, `/` searches, `n` adds a note. Links: `#board=…&part=…&pin=…&signal=…`, kept up to date in the address. Licence and source are links.

## What was checked
- `convert.py` checks that track ends lying inside a pad carry that pad's net. Matches / mismatches: a4000 8968 / 2, a500p 3747 / 4, a2000 6052 / 0. It fails if mismatches rise above these.
- `test_viewer.py` checks that clicking the centre of each pad finds that pad's signal, on each side where it is visible: 5458, 4268 and 7674 checks, no failures.
- A4000 pin nets were compared with scratje/a4000: 3408 the same. The other 516 are 513 `GROUND` / `GND` naming differences and 3 pins named `!ABOE1` there and `N$43099` here.
- **Not checked:** nothing has been compared with a physical board.

## Known issues
- A4000 CN300 pin 26 (resolved 16 December 2026): the `N$652` track ends 3.19 mm from the centre of this 2.54 mm-radius round pad, in the corner of its square but not on it. `convert.check()` treated every pad as a square; it now tests round pads as circles, and the A4000 has no mismatches.
- A500+ P1 pin 87 has no net, and tracks A13 to A16 end in it. Not investigated.
- A4000 ground and +5V planes are not drawn, because the KiCad file has the zones without fills. The pins are still listed.
- 317 of 882 A4000 nets have generated names (`N$...`).
- 19 A4000 parts have no value. R465 is in the parts list twice (1 Ohm and 10K), so both are shown; U154 differs by PAL/NTSC.
- The A4000 KiCad file has 744 pads of size 0.001 mm and puts every SMD pad on the top side. `fix` in `convert.py` corrects size and side from scratje_a4000.
- Footprints without pads are dropped (7, 3 and 0).

## Data format (`build/boards.json`; per board in `dist/data/<id>.json`, typed in `web/src/types.ts`)
An array of boards. Coordinates are integers in 0.01 mm with y pointing down. Layers: 0 top, 1 bottom, 2 and 3 inner.
- `nets`: names; everything else uses the index, -1 for none
- `tracks`: `[net, top, bottom, in1, in2]`, each layer a flat list of `x1,y1,x2,y2,width`
- `vias`: `[x, y, diameter, net]`
- `polys`: `[layer, net, [x,y,...]]`, filled copper
- `parts`: `[ref, value, side, pads, outlines]`; pad = `[pin, x, y, w, h, angle, shape (0 rect, 1 round/oval), layer (0, 1, or 2 = through-hole), net]`. Note that layer 2 means through-hole for pads but inner 1 for tracks.
- `outline`: board edge, lists of `x,y,...`
- `pinouts` (in `data/<id>.json` only, when the board has `pinouts.yaml`): `{sources: {key: {cite, url}}, ports: [{ref, port, name, connector, note, checked, pins: [[n, signal, desc, why, src[], board net, status, note]]}]}`

`tools/export_data.py` splits it into `data/<id>.json` (`format: 1`) and `data/index.json` (name, kind, credit, licence with link, source link, schematic link, note), in the manifest's `order`. `tools/make_offline.py` embeds both in the offline file as `window.ABV_DATA`. A new licence needs a link in `tools/licences.py`.

## Backlog (Stefan's ideas, in the order given)
- 3D: ride along a trace through the board ("POV follow a trace").
- The top menu as a sidebar that can be toggled, to leave room for the board.
- Notes in a list; clicking one goes to its spot on the board.
- Rebase the UI on daisyUI.
- Clicking an existing note shows it first; edit and delete sit behind a "..." menu.
- An X to close an open note.
- Parts lists pulled from the schematic PDFs.
- Assembly / component locator mode: a button like Schematic that opens a categorised checklist of parts, saved as you go so a build over many sessions keeps its place. Repair mode stays the default (16 December 2026).
- 3D minors: Esc does not move the camera, arrow keys do not pan, Turn goes one way only, notes are not shown in 3D.

## Next steps
1. **A1200**, through the ReAmiga 1200 layout (Sprint-Layout file, needs the `.lay6` reader planned in milestone 7).
   - Files: https://www.reamiga.info/webfiles/R1200/ (Stefan, 16 December 2026). They differ slightly from the Commodore board, so the board's note must say how. Check their licence before using them.
   - Schematics: https://www.amigawiki.org/doku.php?id=en:service:schematics lists searchable PDFs for A1200 Rev 1 and Rev 2, and for A500 Rev 6, A600, A2000, A3000, A3000T, A4000, A4000CR, A4000T and CD32. They are CC BY-NC-ND 3.0: shown unchanged with credit, on a non-commercial site (decided 15 December 2026).
   - A schematic gives parts and connections, not positions. Start with a searchable part and signal list, then add positions from scans. The viewer currently needs pad positions, so a list-only board needs a small change.
   - Extracting nets from a schematic PDF has not been tried. Check results by hand.
2. **A3000**, from the ReAmiga 3000 Rev 9.4 files: http://www.reamiga.info/webfiles/R3000/A3000Rev94.zip (Stefan, 16 December 2026). Check the format and licence first; the schematic set A3000 is already linked.
3. **A4000CR** (ReAmiga 4000CR): https://www.reamiga.info/webfiles/Re4000CR/ReAmiga4000CR.zip, and **CD32** (ReCD32): https://www.reamiga.info/webfiles/ReCD32/ReCD32.zip (Stefan, 16 December 2026). Same checks: format, licence, and how each differs from the Commodore board.
4. Replace `N$...` names. `sources/Acill_A4000RevB/ASCII/A4000-Replica-Schematics-Acill.txt` (PADS Logic export) has named signals and may help. Untried.
