# Milestone 7: Sprint-Layout boards (ReAmiga) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publish John Hertell's ReAmiga boards (every ReAmiga 1200 revision plus his A1200 clone, A3000 Rev 9.4, ReAmiga 4000CR, ReCD32) in the viewer, read from their Sprint-Layout `.lay6` files and Gerbers, with connections taken only from copper.

**Architecture:** `tools/sprint.py` reads `.lay6` (a Python port of KiCad's GPL `sprint_layout_parser.cpp`, pinned at KiCad commit 56535244d71ed1dddb33a67337bdd61e3c05a169). `tools/gerber.py` reads the RS-274X copper layers and draws each into a bitmap. `tools/sprint_board.py` turns a `.lay6` board plus its Gerbers into the `boards.json` board format: nets are the connected regions of copper, joined between layers at plated holes, with generated names. An independent vector check on the outer layers must agree. Sources are zip downloads pinned by sha256.

**Tech Stack:** Python 3.12, numpy, scipy (`ndimage.label`), Pillow (`ImageDraw`), pytest; the existing TypeScript viewer.

**Spec:** `docs/superpowers/specs/2026-12-15-amiga-board-explorer-design.md`, section 8 ("Readers needed") and section 10, milestone 7.

## Global Constraints
- Never guess a connection. Touching copper is a connection. Missing copper is not proof of no connection: these boards carry the banner "Connections are from copper only: a missing line is not proof that there is no connection."
- Decided by Stefan (16 December 2026):
  - Pads are labelled "pad N" in file order with a note that these are not pin numbers. Port pinouts are not mapped on these boards.
  - Inner planes come from the boards' own Gerbers.
  - Every A1200 revision is published.
- Licence as the author wrote it: "open project ... if you change it let it be open ... ok to sell on a hobby basis; companies ask first". Credit John Hertell, plus Róbert Tihanyi on the 4000CR and CD32. No email addresses anywhere public.
- Only the main board of a multi-board file is used (first board, or by name).
- The output stays one offline HTML file. Every board is under 3 MB gzipped (existing test).
- Downloads and extracted files stay in `sources/`, which is never committed. The KiCad sample boards used as test data are fetched, not committed.

## Review Focus
1. Two nets merged by the bitmap: copper gaps narrower than a pixel. Use 0.02 mm pixels. The vector check on the outer layers must agree pad for pad. Report the narrowest gap.
2. Gerber and `.lay6` misaligned (offset, mirrored bottom layer, units): every plated hole must land on copper in every layer where its pad exists.
3. Non-plated holes, and pads with `plated == 0`, must not join layers.
4. "Pad N" must never be shown as a pin number: in the panel, the tooltip, links, the star view and search.
5. A `.lay6` version other than 6, or a truncated file, fails with a clear message and never yields a half board.

---

### Task 1: Archive sources
**Files:** `tools/manifest.py`, `tools/fetch_sources.py`, `tests/test_manifest.py`
- A source has either `commit` (git) or `sha256` + an https `url` of a zip.
- `fetch_sources` downloads the zip, checks the sha256, and unpacks it, including zips nested inside it, into `sources/<name>/`.
- Tests: a manifest with both `commit` and `sha256`, or neither, is rejected; a sha256 mismatch fails without leaving files.

### Task 2: `.lay6` reader
**Files:** `tools/sprint.py`, `tests/test_sprint.py`
- `read(path) -> File(version, boards: [Board(name, size, ground_plane[7], multilayer, objects)], project)`. Objects are as in KiCad's `OBJECT`. Component text objects (type 7, `tht_shape == 1`) carry `component` data.
- Version 6 only. Anything else raises `SprintError` with the version. A truncated file raises `SprintError`.
- Tests:
  - a synthetic file written by a test helper (header, one board, a line, a THT pad, an SMD pad, a component text, the connection records) reads back field for field;
  - version 5 is refused;
  - a truncated file is refused;
  - when `sources/kicad_sprint` is present, all 17 KiCad sample boards read, and `amiga2000-remake.lay6` has more than 50 components (KiCad's own expectation).

### Task 3: Gerber copper reader
**Files:** `tools/gerber.py`, `tests/test_gerber.py`
- `read(text) -> Layer(units, shapes)` for the subset Sprint writes:
  - `%FS`, `%MO`;
  - apertures C, R, O and P;
  - D01/D02/D03 with G01 (linear) and G02/G03 (arcs);
  - regions G36/G37;
  - polarity `%LPD%`/`%LPC%`.
- An unknown command raises `GerberError`.
- `raster(layer, box, px_mm) -> numpy bool array` (Pillow drawing, clear polarity erases).
- Tests:
  - a circle flash, a stroked line, a region and a clear-polarity hole each draw where expected;
  - two tracks 0.1 mm apart stay separate at 0.02 mm pixels;
  - an unknown command fails.

### Task 4: Board from `.lay6` and Gerbers
**Files:** `tools/sprint_board.py`, `tests/test_sprint_board.py`
- `convert(lay6_path, gerbers: {top, bottom, inner1, inner2}, meta, board_name=None) -> board dict` in the `boards.json` format:
  - parts from component texts, with pads grouped by `component_id`. Pads are named "1".."N" in file order, and the board gets `pin_names: 'file-order'`;
  - tracks from lines on copper layers 1/3/5/6, mapped to top, bottom, inner1, inner2;
  - vias: THT pads with no component;
  - polygons from filled polys;
  - the outline from layer 7.
- Nets:
  - label each copper layer's bitmap (scipy, 8-connectivity);
  - join regions at every plated THT pad or via, drawn on each layer;
  - each set of joined regions that touches a pad is one net, named `Net-(REF-PadN)` after its first pad.
- Alignment: the offset between the `.lay6` and the Gerbers is found from the plated holes and checked: every plated hole must be on copper on top and bottom.
- Vector check: on the top and bottom layers, pads connected by lines and pads in the `.lay6` must sit in the same nets as in the bitmap. Any difference raises an error.
- Tests (synthetic boards):
  - two pads joined by a top track form one net;
  - a pad on an inner plane via a THT hole joins the plane;
  - a non-plated hole does not join layers;
  - a 0.1 mm gap keeps two nets apart;
  - a misaligned Gerber is reported.
- Real boards (skipped if the sources are missing): the CD32 converts, the vector check agrees, and the narrowest gap between different nets is printed.

### Task 5: Manifests and conversion
**Files:** `boards/rea1200-r10/`, `rea1200-r11`, `rea1200-r12`, `rea1200-r14`, `rea1200-r141`, `rea1200-r15`, `rea1200-r17`, `a1200-clone`, `rea3000`, `rea4000cr`, `recd32` (each `board.yaml`); `tools/convert.py` (reader `sprint`); `tools/licences.py`; `tests/golden.json`
- Each `board.yaml` records:
  - the source zip URL and its sha256;
  - `layout: {reader: sprint, path, board, gerbers}`;
  - the author's terms in the note;
  - the `kind` from the board's ABOUT text.
- No schematic link unless a set matches: A1200 R1/R2, A3000 and CD32 sets exist, so each is linked with `same_revision: false` and a note.
- `power_nets` stays empty: generated names only.
- `convert.py` dispatches on `reader`.
- Tests: the golden pad and track counts for every new board, and the existing size test passes.

### Task 6: Viewer
**Files:** `web/src/types.ts`, `web/src/panel.ts`, `web/src/main.ts`, `web/src/render.ts` (tooltip), `web/index.html`, `tools/test_viewer.py`
- With `pin_names === 'file-order'`:
  - rows read "Pad 3";
  - the panel says once: "This board's file has no pin numbers: pads are numbered in file order, not by pin.";
  - the tooltip says "pad";
  - the banner says connections are from copper only.
- Links keep `pin=` and are labelled the same way.
- Viewer checks: the A1200 Rev 1.7 opens, shows "Pad" and never "Pin" for its parts, shows the banner, and the star view works.

### Task 7: Contribution kit and docs
**Files:** `AGENTS.md`, `CONTRIBUTING.md`, `README.md`, `HANDOFF.md`
- `AGENTS.md` and `CONTRIBUTING.md` hold the board-adding checklist from the spec's section 8. README lists the boards and the copper-only rule. HANDOFF covers the format, the readers and the known limits.
- Then: final review (opus) with the Review Focus, fixes test-first, PR, CI, ff-only merge, deploy, live test.
