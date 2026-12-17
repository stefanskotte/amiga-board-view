# Handoff

## Background
amigapcb.org (Amiga PCB Explorer by Chris / Scrat) was retired on 15 December 2026. Amiga Board View is an open replacement, built only from openly licensed sources, with AmigaWiki schematics alongside. The plan and its reasons are in `docs/superpowers/specs/2026-12-15-amiga-board-explorer-design.md`.

Chris's farewell notice says the raw board data was never meant to be public and asks people to respect that. So nothing here was taken from his site, from beavertail.co.uk or from github.com/benur75/Amiga-PCB-explorer-Custom. One source, scratje/a4000, does originate from amigapcb.org, but its README says it was released under GPL v3 or later.

On 16 December 2026 the agreement over Chris's data passed to Stefan, who decided to publish Chris's ten boards under CC BY-SA 4.0, credited to Chris (Stefan and the previous holder had donated to him). The data is at https://github.com/stefanskotte/amigapcb-data, holding Chris's JSON only. `tools/amigapcb_board.py` reads it: pins and netlist from `parts.json`, connections from the copper artwork (traced like the Gerbers, inner planes not traced). Each board's pins and layers line up at a shift found by voting (it differs from board to board). Where the netlist and the copper disagree the pin is shown as unknown, never guessed; the counts are in each board's note. The netlist's unnamed nodes (a node number with no name, such as CD32 U30 pin 12 on node 420) only fill in pins that would otherwise be unknown, and only where the copper touching them reaches no other net; node 0 is no connection (17 December 2026: CD32 210 to 186 unknown pins, A1200 Rev 1D1 307 to 247). The silkscreen (SST, SSB) is kept whole: a stroke belongs to the part whose pads its middle sits on, with all of it close round them; the rest is drawn as board silkscreen (`silk` in the board data). The boards have no outline: the edge is a rectangle round the pads, so the CD32 ones look wider than they are. Never publish the previous holder's app code, mirroring tools or request files.

## Live
- Site: https://amigainfo.com (www redirects to it; also https://amiga-board-view.vercel.app). DNS is on Cloudflare, DNS only. Visits are counted with Plausible on these hosts only, never offline or locally (`web/src/stats.ts`). Vercel team "Stefan Skotte's projects", project `amiga-board-view`).
- Repo: https://github.com/stefanskotte/amiga-board-view (public, GPL-3.0-or-later code).
- Deploys: GitHub Actions (`.github/workflows/ci.yml`) fetches the pinned sources, converts, builds and runs every check. Pushes to `main` go to production; pull requests from this repo get a preview link as a comment. Fork pull requests are checked but not deployed. Secrets: `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`.
- Milestone 1 (foundation) done on 15 December 2026.
- Milestone 2 (the new viewer at parity, plus the UX review's fixes) done on 16 December 2026; pinch-zoom checked by hand on a real device.
- Milestones 3 to 6 (star view, schematics, 3D, port pinouts) done on 16 December 2026. Milestone 7 (the ReAmiga boards, from Sprint-Layout and Gerbers) on 16 December 2026; plan in `docs/superpowers/plans/2026-12-16-milestone-7-sprint-boards.md`.

## State
Working: the site (`dist/index.html`, which loads `dist/data/<id>.json` per board) and the offline file `dist/Amiga-Board-View.html` (every board embedded), with fourteen boards. The viewer is a Vite + TypeScript app in `web/src/`: pure logic (`model`, `view`, `hit`, `search`, `url`, `data`) with unit tests, plus `render`, `panel` and `main`. Each board is described by `boards/<id>/board.yaml`.

| id | Board | Source in `sources/` | Licence |
|---|---|---|---|
| a4000 | A4000 Rev B | Acill_A4000RevB (layout, parts list), scratje_a4000 (pad sizes and sides) | GPL-3.0 |
| a500p | A500+, remake of Rev 8A.1 | SukkoPera_Raemixx500 | CC BY-NC-SA 4.0 |
| a2000 | A2000 Rev 6.2, remake | rhaamo_a2000 | CC0 |
| rea1200-r10, -r11, -r12, -r14, -r141, -r15, -r17 | ReAmiga 1200 Rev 1.0 to 1.7, one per revision | reamiga_<zip name> (zips from reamiga.info, pinned by sha256) | ReAmiga terms |
| a1200-clone | A1200 Rev 1D.4 clone (untested, says its author) | reamiga_a1200-clone | ReAmiga terms |
| rea3000 | A3000 Rev 9.4 remake | reamiga_a3000rev94 | ReAmiga terms |
| rea4000cr | ReAmiga 4000CR, from A4000 CR Rev D | reamiga_reamiga4000cr | ReAmiga terms |
| recd32 | ReCD32 | reamiga_recd32 | ReAmiga terms |

Licences differ per board. The site and the offline file are aggregates: each board keeps its own licence and notice, and no board's data is relicensed. The code is GPL-3.0-or-later.

Viewer: pan, zoom (a mouse-wheel notch is eased; trackpads pass straight through), pinch, top/bottom flip, layer toggles, search by part, value or signal, up to 8 highlighted signals with pin lists. Star view (`web/src/star.ts`): an open part draws lines to every part sharing a net, weighted by count, dashed to the far side; power and ground (`power_nets` in each `board.yaml`, named by hand) are left out unless included; a chosen pin narrows it to that net; pins with no net are counted, never drawn. `test_viewer.py` checks every part's star on every board against its own computation from the data. 3D view (`web/src/three3d.ts`, pure helpers in `board3d.ts`, three.js MIT): each part carries a 6th element `body = [x0, y0, x1, y1, x2, y2, height, class]`, three corners of a box (c3 = c0 + c2 - c1) and the height in 0.01 mm, written by `tools/convert.py` from the footprint's silkscreen (or its pads) in footprint coordinates. Heights are always estimates from `tools/heights.py` (footprint name, reference prefix, pad layout; the A4000's footprints are anonymous `PACKAGE_nnnn`), and the pane says so. Each face is the 2D `paint()` drawn into a canvas texture up to 4096 px on the long side, redrawn when the signals change; clicks are raycast to the face and handed to `hitPad`, so 2D and 3D pick the same pad. Layers apart (`paintLayer`) draws each copper layer on its own sheet and the followed signals' vias and through-hole pins as posts. A four-layer board's inner layer with no copper in the data (A4000 inner 2, the ground and +5V planes) still gets a sheet: its outline and the words "not in the source data". Part references float over the boxes when Labels is on. Phones get 2048 px textures; a lost WebGL context goes back to 2D with a message. Turns are tracked as a target angle, so quick presses add up. No WebGL: a message, 2D stays. Not done: KiCad 3D models (GLB) per board, measured heights, part boxes in the stack-up. Port pinouts (`tools/pinouts.py`, viewer `web/src/ports.ts`): `pinouts/<port>.yaml` holds a connector (`dsub` with pins and gender as found on the machine; `pads`, drawn from the board's own pad positions; or `table` with `why`) and its pins (`signal`, `NC`, or `null` with `why`; `desc`; `src`; `nets`, the board net names that count as a match, wildcards allowed, compared without sheet path, `~`, `_`, a trailing `*` or case; `models: {a500|a2000|a4000: {...}}` overrides). `boards/<id>/pinouts.yaml` has `model`, `ports` (ref to port, optional `name`, `checked`: what it was compared with by hand) and `known` (`CN300.9` or `CN900.3-18`: why the board differs). Status per pin: agree, differ, noname (auto names `Net-(…)`, `N$…`), open (no net), nopad, nc, unknown. `export_data.py` fails on a differ/open/nopad with no `known` note, and on a note with nothing to explain. D-sub faces: male, pin 1 top left looking in; a female socket is the mirror; from behind mirrors again; the label always says which.

Schematics (`schematics.yaml`, `tools/fetch_schematics.py`, `tools/schematics.py`, `web/src/schem.ts`, `schemui.ts`): the AmigaWiki PDFs are downloaded at a pinned SHA-256 (a copy in the ignored `schematics/` folder is used when it matches), published unchanged as `data/sch/<id>.pdf` and drawn in the browser with pdf.js (copied from `node_modules` into `pdfjs/` at build, loaded only when a sheet is opened). `pdftotext -bbox` (Poppler) gives the word index `data/sch/<id>.json`. SVG conversion was tried first and dropped: about 270 MB, over Vercel's 100 MB CLI upload limit on Hobby. A board links its set with `schematic: {set, same_revision, note}`; another revision makes every highlight possible and shows the note. Matching rules are in `schem.ts` and its tests. Not done yet from spec 8.4: parts lists with values from every PDF, scans (OCR), a reference mapping for renumbered boards. The offline file has no schematics (size) and says so.

Sprint-Layout boards (milestone 7; `tools/sprint.py`, `tools/gerber.py`, `tools/sprint_board.py`). Stefan, 16 December 2026: "sprint is actually terrible, so go with gerbers". So:
- the `.lay6` (read by `sprint.py`, a port of KiCad's GPL Sprint-Layout parser, v6 files only) gives parts, values, pads and which pads are drilled through-hole pads;
- the Gerbers (`gerber.py`: apertures C and R, strokes, arcs, regions, LPC/LPD polarity) give all copper. Each copper layer is drawn into a raster at 0.025 mm and labelled with `scipy.ndimage.label`; drilled through-hole pads join the layers; a net is a group of joined copper that reaches a part's pad, named `Net-(REF-PadN)` after its first pad. CD32 gives the same nets at 0.0125 mm;
- the `.lay6` and the Gerbers are lined up by voting on pad and flash offsets (some ReAmiga 1200 files are shifted by up to 224 mm); fewer than half the pads within 0.05 mm stops the build;
- each track drawn in the `.lay6` must join pads the Gerbers also join (`_vector_check`), or the build stops ("not the same revision");
- copper is also labelled one pixel thinner; if pads of one region fall apart there, they were joined only by a sliver of 0.05 mm or less, and the build stops (a merge the raster could have made; real tracks here are 0.1 mm and more). Every ReAmiga board gives the same nets at 0.02 mm as at 0.025 mm, and five at 0.0125 mm;
- a Gerber with no `M02` is refused (a cut-off inner layer would lose the clearances after its plane), and zips are unpacked into `<name>.part` and renamed when whole;
- a pad with no copper under it stops the build. A bare hole (outer ring no bigger than its drill) is left out; a through-hole pad with no drill is a single-layer pad (Rev 1.7's U13-OPT centre pad);
- an empty reference becomes `(unnamed k)`, a repeated one `REF (2)`, in component order;
- these boards carry `pin_names: 'file-order'` (the viewer says "pad", never "pin", and explains it once on each part) and `copper_only: true` (a banner: a missing line is not proof of no connection). `plane_nets` are the nets whose copper covers at least a fifth of an inner layer; with no `power_nets` named, the star view leaves those out ("Include inner-plane nets").

Bench notes (`web/src/notes.ts`, `notesui.ts`): an existing note opens to read (from the list, its marker or a right-click), with an X and Edit / Delete behind "…"; new notes and the Edit buttons open the editor, which also has an X. Notes on a pin, a part or a board spot, in named overlays kept in localStorage per board (`abv-notes:<id>`); export and import as `.notes.json` (an overlay coming back merges, newer edit wins; another board's file is refused); never in links, never mixed with board data. Keys: `f` flips, `0` fits, `/` searches, `n` adds a note. Links: `#board=…&part=…&pin=…&signal=…`, kept up to date in the address. Licence and source are links.

## What was checked
- `convert.py` checks that track ends lying inside a pad carry that pad's net. Mismatches: a4000 0, a500p 4, a2000 0, and 0 on every ReAmiga board. It fails if mismatches rise above these.
- `test_viewer.py` checks that clicking the centre of each pad finds that pad's signal, on each side where it is visible, on every board (counts in its `EXPECT`), with no failures.
- A4000 pin nets were compared with scratje/a4000: 3408 the same. The other 516 are 513 `GROUND` / `GND` naming differences and 3 pins named `!ABOE1` there and `N$43099` here.
- **Not checked:** nothing has been compared with a physical board.

## Build mode (since 16 December 2026; design in `docs/superpowers/specs/2026-12-16-build-mode-design.md`)
- Repair | Build in the top bar. Repair is the default. Build turns the panel's first tab into a checklist and the board into a locator. The link carries `mode=build`, `group=<value>` and `part=<chosen part>`.
- The checklist (`web/src/buildui.ts`): one group per value, or per type where the data has no value (Chris's boards, best effort until values turn up). Groups are sorted into stages, low parts first. The stage rules are in `web/src/build.ts`: value text first, then the reference prefix, then Other. They were checked against every board; what is left in Other is holes and parts no rule can name without guessing. Mounting holes, test points, fiducials and tooling holes are listed but not counted.
- Progress (`web/src/progress.ts`) is kept per board in localStorage under `abv-build:<board>`, as `{ format: 1, board, at: { ref: [ticked 0|1, time] } }`. The latest tick or untick wins across tabs and on import, so a reset is never undone by an older export. Export and import go through a JSON file.
- The highlight (`web/src/buildview.ts`): the board fades, the group is filled in the theme's first signal colour at least 16 px across, and placed parts are grey with a ✓, drawn first so they never hide one still to place. The chosen part gets crosshairs, a second ring and three pulses. Edge arrows point at parts off screen (nearby arrows merge with a count). A bar counts the parts on the other side and flips the board when clicked. In 3D the boxes are coloured the same way.
- On the board: a click chooses a part of a group, a second click ticks it; Space ticks the chosen part, `[` `]` step through the parts still to place, Escape closes the group. In Repair, `[` `]` still step through notes.

## Layout and themes (since 16 December 2026; design in `docs/superpowers/specs/2026-12-16-topbar-themes-design.md`)
- Stefan's rule: nothing floats over the board. The controls are one slim bar (`header#bar`, 46 px; two rows on a phone, with search on its own row). Layers and More are menus that drop down below the bar and close on Escape or a click elsewhere. On a phone ☰ drops down everything that does not fit.
- The panel (`aside#pane`) slides in over the right of the board (a bottom sheet on a phone) when there is something to show: a search, a chosen part or signal, a link, the Notes button or Details. × or Escape closes it. A part opened from anywhere is centred in the board area the panel leaves free (`Viewport.fit` takes an inset).
- The panel has two tabs. Details: search results, or a part (header with ref and value, its note, its port, pins with where each goes, Connected parts grouped as chips, connectors and folded passives, then schematic sheets). Notes: the note being read or written, the overlays, and every note on the board, sortable by date or part.
- Notes: a tag of constant size (✎ U152, a ring and ✎ 3 on a pin) in the theme's note colour; notes in other overlays are grey; tags that would overlap merge into a "+n" badge. Clicks use the drawn tags (`noteAt` in `render.ts`). `[` and `]` go to the previous and next note. Add note is under More, on `n`, right-click, or + Note in a part; a bar on the board says where to click.
- Themes: auto (follows the system), dark, light, slate, contrast and greenboard, in `web/src/app.css`. Each sets daisyUI colours and the board's colours as `--b-*` variables; `theme.ts` reads them into `pal`, which `render.ts`, `schemui.ts` and `three3d.ts` draw with. Chosen in More, remembered as `abv-theme`; a script in the page head sets it before anything draws. Followed signals keep their place in the new theme's colours.
- daisyUI 5 on Tailwind 4, compiled by `@tailwindcss/vite` and inlined; nothing is fetched at run time. Preflight is left out.
- Cascade layers: the page's plain `button`/`select`/`input` styles live in `@layer base` in `web/index.html`, below daisyUI. All other page CSS is unlayered, so it beats daisyUI wherever both set the same property; a `display:none` there still hides a `.btn`. Pressed buttons set `--btn-bg`/`--btn-fg` through `aria-pressed`.

## Known issues
- A4000 CN300 pin 26 (resolved 16 December 2026): the `N$652` track ends 3.19 mm from the centre of this 2.54 mm-radius round pad, in the corner of its square but not on it. `convert.check()` treated every pad as a square; it now tests round pads as circles, and the A4000 has no mismatches.
- A500+ P1 pin 87 has no net, and tracks A13 to A16 end in it. Not investigated.
- A4000 ground and +5V planes are not drawn, because the KiCad file has the zones without fills. The pins are still listed.
- 317 of 882 A4000 nets have generated names (`N$...`).
- 19 A4000 parts have no value. R465 is in the parts list twice (1 Ohm and 10K), so both are shown; U154 differs by PAL/NTSC.
- The A4000 KiCad file has 744 pads of size 0.001 mm and puts every SMD pad on the top side. `fix` in `convert.py` corrects size and side from scratje_a4000.
- Footprints without pads are dropped (7, 3 and 0).
- ReAmiga boards: copper planes that the Gerbers cut with clearances are not drawn as polygons (the connections through them are still found). Nets have generated names, and no power or ground net is named. Pads are numbered in file order, so no port pinouts. `tests/test_schematics.py` allows fewer parts found on the sheets for the A1200 and CD32 remakes (added parts, and E-numbered filters that the sheets don't label).
- From the milestone 7 review, not done yet: a bad `.lay6` or Gerber ends `convert.py` with a traceback, not a `board.yaml:` line (the build still stops); `%IPNEG%` is accepted and ignored (no board uses it); the 5x5 edge fallback when a point lands off copper is silent (it never runs today); only the top layer's alignment is checked (bottom lines up 99% today); notes on file-order boards are anchored to pad numbers, so a re-exported file could move them; the converter tests run at 0.02 mm, the build at 0.025 mm. The A1200 clone's files state no terms; its note quotes the author's later terms and says so (ask the author).
- The Rev 1.5 and 1.7 files also hold the mouse and S-Video boards; only the main board is shown. The A3000 file's LED board is not shown.

## Data format (`build/boards.json`; per board in `dist/data/<id>.json`, typed in `web/src/types.ts`)
An array of boards. Coordinates are integers in 0.01 mm with y pointing down. Layers: 0 top, 1 bottom, 2 and 3 inner.
- `nets`: names; everything else uses the index, -1 for none
- `tracks`: `[net, top, bottom, in1, in2]`, each layer a flat list of `x1,y1,x2,y2,width`
- `vias`: `[x, y, diameter, net]`
- `polys`: `[layer, net, [x,y,...]]`, filled copper
- `parts`: `[ref, value, side, pads, outlines]`; pad = `[pin, x, y, w, h, angle, shape (0 rect, 1 round/oval), layer (0, 1, or 2 = through-hole), net]`. Note that layer 2 means through-hole for pads but inner 1 for tracks.
- `outline`: board edge, lists of `x,y,...`
- `power`: net indexes the star view leaves out by default (from `power_nets`, or a Sprint board's `plane_nets`)
- Sprint boards only: `pin_names: 'file-order'`, `copper_only: true`, `plane_nets`
- `pinouts` (in `data/<id>.json` only, when the board has `pinouts.yaml`): `{sources: {key: {cite, url}}, ports: [{ref, port, name, connector, note, checked, pins: [[n, signal, desc, why, src[], board net, status, note]]}]}`

`tools/export_data.py` splits it into `data/<id>.json` (`format: 1`) and `data/index.json` (name, kind, credit, licence with link, source link, schematic link, note), in the manifest's `order`. `tools/make_offline.py` embeds both in the offline file as `window.ABV_DATA`. A new licence needs a link in `tools/licences.py`.

## Backlog (Stefan's ideas, in the order given)
- 3D: ride along a trace through the board ("POV follow a trace").
- 3D, for fun: a trench-run fly-through, low over the board between the chips, along a signal's traces (17 December 2026, "because we can"). Our own ship, sounds and look: nothing taken from any film.
- Parts lists pulled from the schematic PDFs.
- A "project" per board that holds the notes overlays and the rest of the work state (followed signals, build ticks, view), saved and restored in one go: export/save to a file, import/load it back (17 December 2026).

## Next steps
1. Name the ReAmiga boards' power and ground nets, from the schematics or by measuring, and map their pad numbers to pins where a datasheet makes it certain.
2. Schematics: https://www.amigawiki.org/doku.php?id=en:service:schematics lists searchable PDFs for A1200 Rev 1 and Rev 2, and for A500 Rev 6, A600, A2000, A3000, A3000T, A4000, A4000CR, A4000T and CD32. They are CC BY-NC-ND 3.0: shown unchanged with credit, on a non-commercial site (decided 15 December 2026).
   - Extracting nets from a schematic PDF has not been tried. Check results by hand.
3. Replace `N$...` names. `sources/Acill_A4000RevB/ASCII/A4000-Replica-Schematics-Acill.txt` (PADS Logic export) has named signals and may help. Untried.
