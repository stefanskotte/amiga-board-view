# Silkscreen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show each board's printed silkscreen, from its manufacturing Gerbers (or Chris's SST/SSB layers), in 2D and 3D, on by default.

**Architecture:** A new `tools/silk.py` reads a silkscreen Gerber pair, lines it up with the board by voting pad centres against the same set's top copper flashes, and writes ordered dark/clear items into each board's data as `silkscreen`. The amigapcb reader fills the same field from SST/SSB. The viewer draws each side's items onto an offscreen layer (clear items erase), then lays it on the board; the 3D faces get it through the 2D paint.

**Tech Stack:** Python 3 (stdlib zipfile, existing `tools/gerber.py`), TypeScript canvas (`web/src/render.ts`), vitest, pytest, Playwright (`tools/test_viewer.py`).

**Spec:** `docs/superpowers/specs/2026-12-17-silkscreen-design.md`

## Global Constraints
- What is drawn is what was manufactured: from the silkscreen Gerbers or Chris's SST/SSB, never redrawn from design-file text.
- A mis-aligned silkscreen is worse than none: the build stops instead.
- Silkscreen switch under Layers, on when a board opens.
- No new dependencies (no shapely): knock-outs are composited in the viewer.
- The data key is `silkscreen` (Chris's existing `silk`, the strokes no part claims, stays as it is and keeps belonging to Outlines).

## Rulings on the builder check (my calls; Stefan said go ahead)
- **Clear (LPC) parts are kept, not dropped:** items are ordered and carry polarity; the viewer erases with them. The A4000 NewSilk, A4092 and A4770 use them heavily.
- **Alignment needs 90% of sampled top pads on a copper flash within 0.05 mm,** not 50%. A board below that gets no silkscreen and the build stops with the count; its manifest then drops `silk` with a comment (expected risk: the A4770, Gerbers from PROTO, layout from a later commit).
- **Box check:** silkscreen items wholly outside the outline's box grown by 3 mm are clipped away and counted (Chris's boards have strays far outside); if more than 5% of items fall outside, the build stops (a wrong offset or unit).
- **A4000 NewSilk:** it is the replica's latest silkscreen (2024, redrawn for the replica); the board's info names the file, so the difference from a Commodore board is stated, as the board already says it is a remake.
- **Offline file:** silkscreen goes in if the offline file grows by 15 MB or less; otherwise it is site-only and the offline file says so, as for schematics. Measured in Task 5.
- **Aperture macros:** `gerber.py` grows KiCad's macro primitives (1 circle, 4 outline, 5 polygon, 20 vector line, 21 centre line) with parameter substitution and simple arithmetic; anything else is refused with its name.

## Review Focus
- A bottom silkscreen Gerber that some tool wrote mirrored: expect the 90% pad check, run against the top copper, not to catch it; the box check catches gross cases. Test: a mirrored bottom item set fails `check_box` when the board is off-centre.
- Inch Gerbers (`%MOIN*%`, Sprint boards): coordinates must come out in mm before the vote. Test in Task 1 with an inch fixture.
- A zip member path with folders (`A4000-…/Gerber_TopSilkscreenLayer.GTO`). Test in Task 1.
- Theme switches: the silkscreen colour must follow `pal.silk` after a theme change (the offscreen layer is redrawn, not cached across themes). Browser check in Task 4.
- A board without a silkscreen (A500+): no switch error, Outlines on, Silkscreen disabled with its note. Browser check in Task 4.

---

### Task 1: Gerber macros and silkscreen items

**Files:**
- Modify: `tools/gerber.py` (macro support)
- Create: `tools/silk.py`
- Test: `tests/test_silk.py`, `tests/test_gerber.py` (add)

**Interfaces:**
- Produces: `silk.open_member(root: str, path: str) -> str` (a path `a.zip:inner/f.gto` reads the member; otherwise the file), `silk.items(layer: gerber.Layer, tf: Callable[[float, float], tuple[float, float]]) -> list[list]` returning ordered items `[pol, w, x0, y0, …]` in board units (pol 1 dark, 0 clear; w > 0 stroke width, w == 0 filled ring; a round flash is `[pol, d, x, y, x, y]`, a rectangular flash a filled ring), `silk.simplify(pts: list[float], tol: float) -> list[float]` (Douglas–Peucker on a flat list, keeps both ends), `silk.check_box(items, outline_box, grow=300) -> tuple[list, int]` (keeps items touching the grown box, returns them and the dropped count).
- Gerber: `read()` accepts `%AM…*%` with primitives 1, 4, 5, 20, 21; a flash of a macro aperture becomes region ops (dark/clear per primitive exposure).

- [ ] Step 1: tests in `tests/test_gerber.py`: `test_macro_roundrect_flash_is_a_region` (KiCad's `RoundRect` macro text, flashed once, gives ops whose box is the rect's size ±0.01 mm) and `test_unknown_macro_primitive_is_refused` (primitive 7 raises `GerberError` naming it).
- [ ] Step 2: tests in `tests/test_silk.py`: `test_zip_member_with_folders`, `test_inch_gerber_comes_out_in_mm` (a 1 inch stroke → 2540 units long), `test_items_keep_order_and_polarity` (dark stroke, clear region, dark flash → pols [1, 0, 1]), `test_simplify_keeps_ends_and_drops_collinear`, `test_check_box_drops_far_items_and_counts`, `test_mirrored_set_fails_box` (Review Focus).
- [ ] Step 3: run `.venv/bin/pytest -q tests/test_silk.py tests/test_gerber.py`: FAIL (no module / macro refused).
- [ ] Step 4: implement; simplification tolerance 1 unit (0.01 mm), coordinates rounded to integer units.
- [ ] Step 5: run again: PASS. Commit "silk: read silkscreen Gerbers into ordered items".

### Task 2: Line up and attach, per board

**Files:**
- Modify: `tools/silk.py`, `tools/manifest.py` (optional `silk: {source?, top, bottom, copper}`), `tools/convert.py` (after each board converts: attach), `boards/*/board.yaml` (the Gerber boards in the spec's table)
- Test: `tests/test_silk.py`, `tests/test_manifest.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `silk.align(board: dict, copper: gerber.Layer) -> tuple[int, int, int, int]` returning (DX, DY, hits, sampled) such that board x = round(gx*100) + DX and board y = round(-gy*100) + DY in board units, raising `SilkError` below 90%; `silk.attach(board: dict, cfg: dict, src_root: str) -> dict` returning `{'items': [top, bottom], 'from': [top_path, bottom_path], 'dropped': n}`; board data key `silkscreen: [top_items, bottom_items]` and `silkscreen_from: str`.

- [ ] Step 1: tests: `test_align_finds_offset_and_flip` (synthetic board pads and a copper layer flashed at (x/100 + 5, -(y/100) + 7) → DX, DY recovered within 1 unit), `test_align_refuses_another_revision` (40% of pads moved → `SilkError` with the counts), manifest `test_silk_field_paths` (missing `top` fails; `source` must name a listed source).
- [ ] Step 2: run: FAIL.
- [ ] Step 3: implement; pads used: top surface (layer 0) and through-hole (2) centres; vote on 0.01 mm grid as `sprint_board._align`, then the 0.05 mm check. Add `silk:` to every board in the spec's table (paths there); the Sprint boards point at their `_silkscreen_top.gto`/`_bottom.gbo` with `copper:` their existing top copper.
- [ ] Step 4: `.venv/bin/python tools/convert.py`: each Gerber board prints `silkscreen: N items, M dropped, aligned H/S`; a board failing alignment: remove its `silk:` with a comment giving the counts, rerun.
- [ ] Step 5: test `test_every_gerber_board_has_a_silkscreen` in `tests/test_silk.py` over `build/boards.json` (skip if not built): every board whose manifest has `silk` has two lists, top non-empty; `a500p` has none. PASS. Commit.

### Task 3: Chris's boards from SST/SSB

**Files:**
- Modify: `tools/amigapcb_board.py`
- Test: `tests/test_silk.py`

**Interfaces:**
- Consumes: `silk.items`, `silk.check_box`.
- Produces: the same `silkscreen` and `silkscreen_from` keys on amigapcb boards, using the reader's own shift and its `_layer()`; a board with no SSB gets an empty bottom list.

- [ ] Step 1: test `test_chris_boards_have_silkscreen` (over built data: `a500-r8a` top non-empty and bottom empty; `a4000-r2` both non-empty).
- [ ] Step 2: run: FAIL. Step 3: implement. Step 4: convert, run: PASS. Commit.

### Task 4: Viewer

**Files:**
- Modify: `web/src/types.ts` (`silkscreen?: [number[][], number[][]]`, `silkscreen_from?: string`), `web/src/render.ts`, `web/src/main.ts`, `web/index.html` (switch `#scr` "Silkscreen", checked, before Outlines), `web/src/panel.ts` (info line "Silkscreen: <file>"), `tools/test_viewer.py`
- Test: `web/src/render.test.ts` (or a new `silk.test.ts`), browser checks

**Interfaces:**
- Produces: `silkPaths(items: number[][]): { pol: 0 | 1; fill?: Path2D; stroke?: Path2D; w: number }[]` in a new `web/src/silk.ts` (consecutive items of the same pol and w share one path); `Layers` gains `screen: boolean`.

- [ ] Step 1: vitest `silkPaths` groups runs and keeps order; a zero-length stroke stays (a dot).
- [ ] Step 2: run: FAIL. Step 3: implement. Paint: after pads, before the selection loop: for near side (and far side at 0.15 when Other side is on, mirrored as copper is) draw the groups onto a reused offscreen canvas of the view's size with the view transform (dark: `source-over` in `pal.silk`; clear: `destination-out`), then `drawImage` it at alpha 0.9. On board open: `#sil` (Outlines) unchecked when the board has a silkscreen, checked otherwise; `#scr` disabled with title "No silkscreen in the source data" when it has none.
- [ ] Step 4: browser checks in `tools/test_viewer.py`: ReA4091 Rev 4 opens with Silkscreen on and Outlines off, and toggling Silkscreen changes pixels in a known label spot; A500+ opens with Silkscreen disabled and Outlines on; after a theme change the silkscreen pixels take the new `pal.silk`; 3D face shows silkscreen (a pixel check on the face texture or `state().painted` with screen on).
- [ ] Step 5: vitest, tsc, offline browser suite: PASS. Commit.

### Task 5: Size, offline, docs

**Files:**
- Modify: `tools/export_data.py` / `tools/make_offline.py` (only if over budget), `tests/golden.json`, `HANDOFF.md`, `web/index.html` (About: Layers sentence mentions the silkscreen)

- [ ] Step 1: `tools/build.py`; record site data and offline size before/after. Over 15 MB growth: leave `silkscreen` out of the offline file and add "no silkscreen in this file" where the offline note lists what it lacks.
- [ ] Step 2: update the golden hash, HANDOFF (data format: `silkscreen`; sources table; the rulings above), About text.
- [ ] Step 3: `.venv/bin/pytest -q tests`, `npm --prefix web test`, both browser suites, `check_public.py`: PASS. Commit, PR.
