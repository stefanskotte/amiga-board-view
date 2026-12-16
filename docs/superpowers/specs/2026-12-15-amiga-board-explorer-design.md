# Amiga Board View: design

Date: 2026-12-15. Status: for Stefan's approval.

## 1. Intent

amigapcb.org was retired on 15 December 2026. Its board data was never open, so repairers depended on a site they could not copy, fix or extend. This project replaces it with something open to everyone:

- a tool that helps people repair Amiga boards: find a part, follow a signal, see what an area connects to;
- a home where makers of new and fan-made boards (ReAmiga, A4000TX, A2000EATX, accelerators and others) can add their boards themselves;
- code and data that anyone may use, copy and host, under open licences.

Stefan's words: "We've been taken hostage too long in stuff that isn't open to all." Every decision below follows from that.

## 2. Goals

1. **Star view.** Select a part and see lines to every other part it shares a signal with, as in Mac repair "board view" tools, so you can see at a glance which areas are affected.
2. **3D board.** Turn, tilt and flip the board freely, to match a board lying at any angle on a crowded desk. It works alongside the existing flat 2D view and doesn't replace it.
3. **Fan-made boards from others.** Contributors add boards through pull requests, with agent instructions in the repo that do most of the work of reading the uploaded design files.
4. **Schematics next to the board.** Clicking a part or signal on the board opens the matching schematic sheet and highlights the part's symbol, pin numbers and signal labels. The reverse works too: click in the schematic and the board highlights. This covers the Zorro bus, RTC, I/O, IDE and floppy areas without opening other files.
5. **Port pinouts.** Draw each external port (and the main internal headers) face-on, showing the pin numbering and the signal on each pin, linked to the board.
6. **Hosting.** A static site on Vercel to start. Its long-term home is a section of amigainfo.com. An offline single-file version remains available to download for use at the bench.

## 3. Non-goals

- No user accounts, uploads, comments or server code. Contributions come through GitHub only.
- No editing of boards in the browser.
- No simulation and no layout design. This is a viewer.
- Images rendered from the 3D view don't need to look photographic. Being readable and correct matters more.

## 4. Anti-goals (failures even if everything "works")

- **Showing a connection we don't know.** People cut and bridge traces based on this tool. Anything uncertain is shown as uncertain: "possible", "unverified" or "unknown". It must never appear as fact. The star view, schematic highlights and pinouts all follow this rule.
- **Using data from amigapcb.org, beavertail.co.uk or other PCB Explorer clones**, or anything derived from them (reasons in `HANDOFF.md`).
- **Publishing something that isn't clearly open.** One encumbered board would undermine the "copy it freely" promise for the whole site. Boards and documents of unknown origin stay private until their source is known.
- **Lock-in.** The site must not depend on any Vercel-only feature. Moving to amigainfo.com means copying a folder.
- **A site that is slow on a bench laptop.** Each board loads on its own; nobody downloads every board to look at one.

## 5. Constraints

- Every board shows its source, licence and how it differs from the original board. This is already true today and stays true.
- Licences differ per board (CC0, GPL-3.0, CC BY-NC-SA 4.0, ReAmiga's "keep it open" note, CC BY-NC-ND 3.0 for AmigaWiki schematics). The site never claims one licence for all data. Code and data are licensed separately.
- The site is free and non-commercial. This is needed for the NC sources and is Stefan's intent.
- It works in current desktop browsers and on tablets. Phones get a usable but secondary layout.
- The offline file still works from `file://` with no network.
- Existing checks are kept and must still pass: track ends match pad nets, every pad click finds its own signal, and the known mismatch counts don't grow.

## 6. Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | Static site built from the repo: Python converters produce per-board data and schematic SVGs; a small TypeScript app (Vite, three.js) shows them; Vercel serves the built files | Needs a build step and a small front-end toolchain. No servers, no running costs, and it moves anywhere | **Chosen** |
| B | Keep growing today's single hand-written HTML file | No toolchain, but it would pass 50 MB, everyone would download every board, and contributors would be editing one huge file | Rejected |
| C | A full framework (Next.js) on Vercel | Server rendering isn't needed and it ties the site to Vercel | **Fallback** if A doesn't scale (Stefan, 2026-12-15) |

Other decisions made in the conversation:

- **Contributions:** pull requests on a public GitHub repo, not an upload form (Stefan). Nothing goes live without review.
- **CDN:** static files are served from Vercel's worldwide network. Stefan accepted this. Any server-side code that might ever be added runs in Frankfurt (`fra1`).
- **Schematic highlighting, level 1** (Stefan): jump to the sheet and highlight the part's symbol, pin numbers and named signal labels. Following unlabelled wires in a PDF is out of scope. Real wire-following comes only from schematics in open design files (see 8.4).
- **Private material** (Stefan: "in the end I might just make this private in some areas"): the build supports private boards and documents that are never published (see 9).
- **Sprint-Layout boards:** we write our own open Python reader for `.lay6`, porting KiCad's GPL importer. KiCad 10.0.9, the latest stable release, doesn't include the importer, and the current nightly failed to start on the macOS version used for development (tested 2026-12-15).

## 7. What exists today

`tools/convert.py` reads three KiCad boards (Acill A4000 RevB, Rämixx500 A500+, rhaamo A2000 6.2) into `build/boards.json`. It also applies fixes (A4000 pad sizes and sides from scratje's EAGLE `.brd`) and checks track ends against pad nets. `tools/build.py` embeds the data into `viewer/shell.html`, giving a 6 MB `dist/Amiga-Board-Tracer.html` with 2D pan and zoom, flip, layers, search and up to 8 highlighted signals. `tools/test_viewer.py` uses headless Chrome to check that each pad resolves to its own signal. The data format is described in `HANDOFF.md`. The project is not yet a git repository.

Material available locally, not yet used:
- `schematics/`: 11 AmigaWiki vector PDFs with a real text layer and exact word positions (A500 R6, A600 R1.5 and R2, A1200 R1 and R2, A2000 R6, A3000, A4000 Rb, A4000T R4, CD32 R3), and 3 Commodore scans with no text (A1200 1992, A1200 addendum, A4000 service manual).
- Sprint-Layout boards (`.lay6`), among them ReAmiga 1200 Rev 1.4, ReAmiga 4000CR and CD32 Rev 4.1, some with BOM and component lists. Files whose maker or licence is unknown stay out of the repo until that is known.

## 8. The design

### 8.1 Repository layout

```
boards/<id>/board.yaml     one manifest per board (8.2)
boards/<id>/pinouts.yaml   which connector is which port, pin by pin (8.6)
pinouts/*.yaml             shared port definitions: DB23 video, DB9 joystick, ...
schematics/<set>/          schematic sources (or fetch URLs and checksums) and their licence
tools/                     converters, readers, checks (Python)
web/                       the viewer app (TypeScript, Vite, three.js)
AGENTS.md, CONTRIBUTING.md how to add a board, written for people and for coding agents
private/                   git-ignored: private boards, scans, unknown-origin files
```

`sources/` (third-party design files fetched at pinned commits) stays git-ignored, as today.

### 8.2 Board manifest

Each board has a `board.yaml` that a contributor writes (or their agent writes for them):

- id, display name, revision, kind (`original replica`, `remake`, `new design`), and what it is a version of;
- sources: for each file, the URL and the exact commit or checksum, and which converter reads it (`kicad`, `eagle-brd`, `sprint`);
- licence of each source, with SPDX id where one exists, and attribution text;
- "differs from the original": free text, shown in the viewer;
- `visibility: public | private`;
- linked schematic sets and how their part references map to this board (8.4);
- corrections, like the A4000 pad fix, as named fix steps with a reason;
- known issues, carried into the viewer the way `HANDOFF.md` lists them now;
- expected check counts (for example "2 track-end mismatches") so CI fails if a change makes them worse.

The hard-coded board list in `convert.py` and `build.py` is replaced by reading these manifests.

### 8.3 Board data

The converter writes one data file per board, plus `boards/index.json` (names, revisions, licences, sizes). Coordinates stay integers in 0.01 mm. The structure starts from today's format, with:

- a format version number;
- part height and body outline where known (from the footprint's 3D model reference or a footprint-class table such as DIP, PLCC, QFP, SOIC, electrolytic, connector), with a flag saying whether the height is measured or estimated;
- net classes: power and ground nets are marked so the star view can leave them out by default;
- a per-pad flag for "net unknown" as distinct from "no net".

Size budget: no board over 3 MB compressed. The builder picks the encoding (compact JSON or binary) to stay inside it.

### 8.4 Schematics

**Vector PDFs (AmigaWiki).** At build time, each page is converted to an SVG that keeps the drawing as vectors (Poppler's `pdftocairo -svg` or similar). A word index is built alongside it: every word and its box on the page, from the PDF text layer (`pdftotext -bbox` gives exact positions; checked on A4000 page 3). In the viewer the SVG is shown with pan and zoom, and highlights are drawn as an overlay. The page itself is never altered. This is a format change, not an adaptation.

**Matching board to schematic:**
- Part references are matched exactly (U152 on the board → "U152" on sheet 3). A part found on more than one sheet lists every sheet.
- Signal names are matched after a documented normalisation: case; the active-low prefixes `_`, `/`, `!`, `*`, `~`; and GND/GROUND-style aliases. An exact match is shown as a match. A normalised or partial match (for example the board's `D12` against the sheet's bus label `D(31:0)`, or `_AS` against `AS`) is shown as **possible**, with a different style.
- Pin numbers are **not** highlighted in PDF schematics. The text layer gives where pin numbers are, not which symbol they belong to, and grouping by distance would be a guess. Pin-level highlighting comes with schematics from open design files (milestone 8). *(Builder's call, after review.)*
- Each board's manifest names its schematic set and revision. When the board's revision differs from the schematic's (for example CD32 Rev 4.1 against the CD32 R3 schematic), a banner says so.
- A board whose references were renumbered gets a mapping table in its manifest. Unmapped references simply aren't linked. We never guess them.

**Schematics without a board.** Machines with a schematic but no open layout (A600, A3000, A4000T, ...) are listed under Schematics on their own, with search over the text layer and a parts list. A board entry appears only when a layout exists (for example the A1200 through ReAmiga 1200).

**Parts lists from every PDF** (Stefan, 2026-12-15: "pull parts lists out of all pdfs, regardless"). Every schematic PDF, vector or scan, yields a parts list per machine and revision: reference, value, part number where printed, and the sheets it appears on.
- Vector PDFs: references come from the text layer and are exact. A value or part number is attached to a reference only when the pairing is unambiguous (one candidate inside the symbol's text area, no competing reference closer). Otherwise the value shows as "not read".
- Scans: OCR, every entry marked **unverified**. Where a scan contains a printed parts list or BOM table (as service manuals often do), that table is read in preference to the drawings.
- Where the same machine has several sources (vector schematic, scan, a remake's BOM), they are shown side by side with any disagreement highlighted, never merged silently.
- The extracted lists are published. The scans themselves stay private, linked to archive.org.
- A netlist is still **not** extracted from PDFs. Wires can't be read reliably from them.

**Scanned PDFs.** Shown as zoomable image tiles. Text from OCR may be used for search only, always marked unverified. They are private by default (9).

**Schematics in open design files** (KiCad, and EAGLE/Sprint where possible). These are exported to SVG per sheet with the real netlist, so a signal can be followed along its actual wires. This is the only source of real wire-following, and it comes later (milestone order, 10).

**Reverse direction.** Clicking a highlighted symbol or label in the schematic highlights the part or signal on the board.

### 8.5 Star view

When a part is selected:
- lines go from the part's centre to the centre of every other part that shares at least one known net with it;
- line weight shows how many nets they share. Hovering a line lists those nets;
- power and ground nets are left out by default (otherwise everything connects to everything), with a switch to include them;
- a side list groups the destinations, for example "U300 Gary: 14 signals";
- selecting a single pin narrows the star to that pin's net;
- pads with an unknown net don't produce lines. The list shows "n pins with unknown connection".

The star works in both the 2D and the 3D view.

### 8.6 Port pinouts

`pinouts/*.yaml` defines each standard port once: connector type, pin layout geometry, and the signal per pin, each with a cited source (for example the Amiga Hardware Reference Manual, a board's own design files, or a measurement). This covers the DB23 video and floppy, the DB9 joystick/mouse ports, DB25 parallel and serial, the keyboard connector, audio, and the main internal connectors (Zorro, CPU slot, IDE 40/44, floppy 34, power).

Each board's `pinouts.yaml` says which reference is which port (for example `CN300 = floppy DB23`).

The viewer draws the connector face-on and labels every pin, with a switch between "looking into the port from outside the case" and "seen from the solder side". This is the main cause of mix-ups, so the current orientation is always labelled.

A check compares the pinout's signal names with the board's nets for that connector. Mismatches are listed in the viewer and in CI, never hidden. This is how open questions like A4000 CN300 pin 26 get surfaced.

### 8.7 3D view

Built with three.js:
- the board is the outline extruded to 1.6 mm (or the manifest's thickness);
- copper on each outer layer is drawn into textures at a resolution that stays sharp when zoomed. Pads are separate instanced meshes so they can be clicked and highlighted;
- parts are shown as boxes from their body outline and height. Where a board's design files reference 3D models, the KiCad-exported model (GLB) can replace the box. This is optional per board;
- controls: free orbit with mouse and touch, a "lay flat" button, rotate in 90° steps around the vertical axis, a flip-over button, and a reset;
- selecting, search highlights and the star view use the same state as the 2D view. Switching views keeps the selection.

The flat 2D view stays the main tool for close tracing. 3D is for orientation.

### 8.8 Viewer app

A Vite + TypeScript single-page app with no framework, or a very small one (builder's call). It has:
- a board picker, using URLs per board, part and signal (for example `/a4000?part=U152`), so links can be shared;
- 2D view (ported from `shell.html`, with today's features), 3D view, schematic panel, pinout panel and a split layout: board left, schematic or pinout right, adjustable;
- search, highlighted signals and the info panel as today;
- a source/licence/differences box on every board, as today.

### 8.9 Build, checks and hosting

- **GitHub Actions** runs on every pull request: fetch the pinned sources, run converters, run the checks (track ends against nets, pad clicks, schematic link counts, pinout against nets, size budget), and build the site. Each pull request gets a Vercel preview link.
- On merge to `main`, Actions deploys the prebuilt site to Vercel (`vercel deploy --prebuilt`). Vercel doesn't need Python or Poppler. The Vercel project's function region is set to `fra1` for completeness.
- Data and code are separate works. The site and the offline file are aggregates of separately licensed boards, each carrying its own licence notice, as GPL and CC allow. No board's data is relicensed. *(Builder's call, after review.)*
- The same build produces `Amiga-Board-Tracer-offline.html` (all public boards, 2D and 3D, schematics optional because of size), attached to each GitHub release.
- Moving to amigainfo.com: the built `dist/` folder works under any path prefix (for example `amigainfo.com/boards/`). The base path is a build setting.
- Licence notices: an "About and licences" page lists every source, its licence and attribution, generated from the manifests.

### 8.10 Adding a board (contributors and agents)

`AGENTS.md` is a step-by-step procedure a coding agent can follow when someone brings new design files:
1. Identify the format, revision and licence. Stop and ask if the licence is unclear or the source might be from a non-open explorer site.
2. Write `board.yaml`, fetching sources at a pinned commit.
3. Run the converter and checks and read the reports. Write up each mismatch as a known issue. Never "fix" data by guessing.
4. Link schematics and pinouts, and add a reference mapping if parts were renumbered.
5. Open a pull request with the check results in the description.

`CONTRIBUTING.md` says the same for people. CI enforces the parts that can be checked.

Readers needed: KiCad (exists), EAGLE `.brd` (partly exists, used for the A4000 fix), Sprint-Layout `.lay6` (new: a Python port of KiCad's GPL `SPRINT_LAYOUT_PARSER`, tested against KiCad's own test board, then ReAmiga 1200 and CD32 4.1). For Sprint boards that have no signal names, connections are derived from touching copper only. Then they are shown with generated names, never as named signals. Touching copper counts as a known connection, so it draws star lines. Missing copper does **not** prove there is no connection, because planes and zones may be missing. So these boards carry a banner ("connections from copper; absence of a line is not proof"), and checks never report "not connected" for them. *(Builder's call, after review.)*

## 9. Public and private

Each board and schematic set has `visibility`. A normal build reads `boards/` and publishes public items only. A local build can also read `private/` and produce Stefan's own copy with private items included. Private material is never committed.

Classification (Stefan, 2026-12-15):
- **Public:** Acill A4000 RevB (GPL-3.0), including the pad sizes and sides from scratje/a4000 (released under GPL-3.0-or-later by its author; credited by name), Rämixx500 (CC BY-NC-SA 4.0), rhaamo A2000 (CC0), and ReAmiga boards ("keep it open" note), each with attribution. AmigaWiki vector schematics (CC BY-NC-ND 3.0): shown unchanged with credit to amigawiki.org on every sheet and on the licences page, on a non-commercial site, with highlights as an overlay.
- **Private until the source and licence are known:** any board or document whose maker or licence we can't name yet.
- **Private:** scanned Commodore documents. Link to archive.org instead of hosting them.
- **Never in the repo:** third-party program files.

## 10. Milestones (order)

1. **Foundation:** git repo, licences, manifests replacing hard-coded lists, CI with today's checks, Vercel project, and today's viewer published unchanged as the first public version.
2. **New viewer, same features:** the Vite app with the 2D view, search and highlights at parity, per-board data, offline build. Today's pad-click test passes against it.
3. **Star view.**
4. **Schematics:** AmigaWiki SVG conversion, word index, two-way highlighting, revision banners.
5. **3D view.**
6. **Port pinouts** and the pinout-against-net check.
7. **Contribution kit:** `AGENTS.md`, `CONTRIBUTING.md`, Sprint reader, then new boards as their licences allow (ReAmiga 1200, ReAmiga 4000CR, then others).
8. **Open design-file schematics** with real wire-following.

Each milestone ends deployed and usable.

## 11. Decided by Stefan (2026-12-15)

- **Name:** Amiga Board View.
- **Code licence:** GPL-3.0-or-later. Board data keeps each source's licence.
- **Repo:** `github.com/stefanskotte/amiga-board-view` (public).
- **Hosting:** Vercel team "Stefan Skotte's projects", new project `amiga-board-view`.
- **A4000 pad fix from scratje/a4000:** publish it, with credit (option a).
- **AmigaWiki schematics:** public, shown with credits.

## 12. Left to the builder

The front-end libraries beyond three.js, the data encoding, the texture resolution strategy, the footprint-class height table, the UI layout details within the constraints above, and the CI and test structure.

## 13. Backlog (ideas, not yet scheduled)

- **Ideas from FlexBV** (https://pldaniels.com/flexbv6/, Stefan, 2026-12-15): look through its feature set when milestone 5 (3D) starts. In particular, **viewing the layer stack-up in 3D**: layers pulled apart vertically so inner layers, vias and through-hole pins can be seen between them. This matters for the four-layer A4000, whose inner planes are hidden today.
- **Smooth mouse-wheel zoom** (Stefan, 2026-12-16): zooming with a mouse wheel should feel fluid; today it jumps a level per notch. Cause: each wheel event applies its whole step at once (`web/src/main.ts`, the `wheel` listener: about 15% per notch at `deltaY` 100), so a notched mouse steps, while a trackpad's many small events look smooth. Fix: add each event's step to a target zoom and ease the view towards it over about 120 ms per frame, keeping the point under the cursor fixed; handle `deltaMode` line and page units (Firefox) by scaling them to pixels.
- **Bench notes on pins and parts** (suggested by a repairer on Discord, accepted by Stefan, 2026-12-16): click a pin, part or signal and leave a note ("measured 4.9 V", "continuity to U300 pin 12 OK", "replaced"), so a repair can be worked through and picked up later; the note shows when the pin is clicked again. Sketch: notes are kept in the browser (localStorage, per board), with a small marker on noted pins and a "Notes" list in the panel. A notes overlay can be exported to a file and imported again, so it can be shared or attached to a repair log; no server and no accounts, so it also works in the offline file. A note is the user's own record and is always shown as such, never mixed with the board's source data.
- **Ride along a trace in 3D** (Stefan, 2026-12-16, "bragging rights"): in the 3D view (milestone 5), pick a signal and fly a first-person camera along it: along the copper on its layer, down through each via to the next layer, and on to every pad on the net, with the parts around it in 3D. Uses only the board's own tracks and vias, so it follows the real copper and never a guessed path; a gap the data doesn't join is shown as a gap.
- **Menu as a sidebar** (Stefan, 2026-12-16): move the top bar's controls (board picker, side, layers, clear, copy link, about) into a sidebar that can be shown and hidden, so the board gets the full height. Keep the keys and a small button to bring the sidebar back; on phones it slides over the board.
- **Notes list you can always reach** (Stefan, 2026-12-16): a Notes button that opens the list of notes from anywhere (also with a part open or a search typed), every overlay or just one, each row clickable: it moves the board to the note's spot, opens the part or follows the pin's signal, flashes the spot and shows the note. Today the list shows only when no part is open and the search box is empty.
- **Rebase the interface on daisyUI** (Stefan, 2026-12-16): move the hand-written CSS in `web/index.html` to Tailwind CSS with daisyUI components (buttons, selects, drawer, modal, toasts, tabs), dark theme. Fits well with the sidebar menu item (a daisyUI drawer). Must still build into the one offline HTML file (Tailwind compiles to plain CSS at build time, so it does), and the browser checks keep passing.
- **Opening a note shows it, editing comes after** (Stefan, 2026-12-16): clicking an existing note shows its text read-only, with a "…" menu (or similar) for Edit and Delete, instead of opening the editor with Save, Edit and Delete straight away. Writing a new note still opens the editor directly.
- **Close a note with an X** (Stefan, 2026-12-16): an opened note card gets an X in its corner to close it; today it stays open until something else is clicked.
