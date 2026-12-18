# Schematic Reader Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Read the AmigaWiki schematic PDFs into per-pin connection lists, measure the reader against two boards with real netlists, and use it to settle disputed pins on Chris's boards where the schematic agrees with the copper.

**Architecture:** `tools/schread.py` turns each PDF page into words (Poppler `pdftotext -bbox`, as `tools/schematics.py` does) and stroked segments (`pdftocairo -svg`). It joins the wires into nets, ties pin numbers to part symbols, and caches `{ref: {pin: [net, page, x, y]}}` per PDF in `build/sch/`. `tools/schcheck.py` measures that against the A2000 and A4000 replica netlists. `tools/amigapcb_board.convert` takes the sheet as an optional argument and applies rule (c). The viewer says what the schematic gives and links to the spot.

**Tech Stack:** Python 3 (stdlib, Poppler command-line tools already used by the build), pytest; TypeScript viewer (`web/src/panel.ts`), vitest; Playwright browser checks (`tools/test_viewer.py`).

**Spec:** `docs/superpowers/specs/2026-12-18-schematic-reader-design.md`

## Global Constraints

- Never guess a connection. A pin is named from the schematic only where the schematic agrees with the copper (rule (c)). Otherwise the pin stays without a net and says what the design intends.
- Settle only on boards whose `board.yaml` has `schematic: {same_revision: true}` (A4000T Rev 4, CD32 Rev 3). Elsewhere, show "the schematic suggests …" only.
- Settling is enabled only when the measured agreement is at least 99.5% on both answer-key boards (rhaamo A2000 against `A2000_R6`, Acill A4000 replica against `A4000_Rb`). Below the bar, only "suggests" wording.
- The schematic PDFs stay unchanged (CC BY-NC-ND 3.0). Only facts are extracted. Every pin the schematic settles credits its schematic and links to the page and spot.
- The output stays one HTML file that works from `file://`. The reader's results are data in `boards.json`.
- Names are compared with `pinouts.norm` (sheet path and case dropped; `~X`, `_X` and `X*` all become `_X`).
- Commit only as `521625+stefanskotte@users.noreply.github.com`. Commit messages end with the Claude-Session line. Edit `web/`, never `dist/`.

## Review Focus

1. A part drawn as several units on different sheets (a 74F00's four gates plus its power unit), each labelled U156: all of its pins must land under one reference. Test in Task 3.
2. Two wires that cross without a junction dot must stay two nets, and a T without a dot must still join (a wire end on another wire's middle). Test in Task 2.
3. A pin number word that is also a net label (the "8" beside U156 against a bus label "D8"): pins take only number words at a stub's outer end, and labels only words lying on a wire. Test in Task 3.
4. A schematic reference with no part on the board, or a board pin missing from the sheet: the reader is silent (`null`), never a match. Test in Task 6.
5. Off-sheet names that differ only by case or polarity mark (`_STERM`, `~STERM`, `STERM*`): they join by `pinouts.norm`, while `STERM` and `_STERM` stay apart. Test in Task 4.

---

### Task 1: Page geometry and drawing style

**Files:**
- Create: `tools/schread.py`
- Test: `tests/test_schread.py`

**Interfaces:**
- Produces: `Seg = tuple[float, float, float, float, str, float]` (x0, y0, x1, y1, stroke colour as `'r,g,b'` in percent with 1 decimal, width), in PDF points with y down, the same frame as the word boxes. `Dot = tuple[float, float, float]` (x, y, r) for small filled circles. `page_geometry(svg: str) -> tuple[list[Seg], list[Dot]]`. `STYLE: dict[str, set[tuple[str, float]]]` with keys `'wire'`, `'body'`, `'pin'`, holding the (colour, width) pairs found in the survey. `svg_pages(pdf: str) -> list[str]` runs `pdftocairo -svg` per page.

- [ ] **Step 1: Survey (no code kept).** Render pages 1–3 of `sources/schematics/A4000T_R4.pdf` and `A2000_R6.pdf` with `pdftocairo -svg`. Group the stroked paths by (colour, width), and match each group by eye to wires, symbol bodies, pin stubs, the frame and the title block. Write the table into `STYLE`, with a comment per entry saying how it was told apart. If the two PDFs differ in style, `STYLE` is keyed per schematic id and Task 4 picks the entry.
- [ ] **Step 2: Failing tests.**
  - `test_page_geometry_splits_paths_into_segments`: a hand-written SVG with one polyline path `M 0 0 L 10 0 L 10 5`, stroke `rgb(0%,26.7%,0%)`, width 1.2, and a `transform="matrix(1,0,0,1,5,5)"` group. It gives two segments, `(5,5,15,5,'0.0,26.7,0.0',1.2)` and `(15,5,15,10,…)`, and no dots.
  - `test_a_small_filled_circle_is_a_dot`: a filled path made of 4 Béziers around (20, 20) with radius 1.5 gives `[(20.0, 20.0, 1.5)]` and no segments.
  - `test_glyph_paths_are_ignored`: paths inside `<symbol>` / `<g id="glyph…">` give nothing.
- [ ] **Step 3: Run.** `.venv/bin/pytest -q tests/test_schread.py`. Expected: FAIL (no module `schread`).
- [ ] **Step 4: Implement `page_geometry` and `svg_pages`.** Use the standard library XML parser. Apply nested `transform` matrices. Curves count only as dot candidates, never as wires. Scale to PDF points: pdftocairo's SVG is already in points, so check that on a real page against a word box.
- [ ] **Step 5: Run.** The same command. Expected: PASS.
- [ ] **Step 6: Commit.** `schread: page geometry and the drawing style of the AmigaWiki sheets`

### Task 2: Wires into nets

**Files:** Modify `tools/schread.py`; test `tests/test_schread.py`.

**Interfaces:**
- Consumes: `Seg`, `Dot`, `STYLE` (Task 1). Words as `[text, x0, y0, x1, y1]` (the `tools/schematics.py` format).
- Produces: `wire_nets(segs: list[Seg], dots: list[Dot], words: list[list], tol: float = 0.3) -> list[WNet]`, where `WNet = {'segs': list[int], 'names': set[str]}`. Names are label words whose box touches a wire of the net (within `tol` plus half the text height), plus power words (`GND`, `+5V`, `+12V`, `-12V`, `-5V`, `VCC`) at a wire end.

- [ ] **Step 1: Failing tests.**
  - `test_wires_that_meet_end_to_end_are_one_net`
  - `test_a_wire_ending_on_another_wire_joins_it`: a T with no dot is one net.
  - `test_wires_that_cross_without_a_dot_stay_apart`: two nets.
  - `test_a_crossing_with_a_dot_joins`: one net.
  - `test_a_label_on_a_wire_names_its_net`: `'_STERM'` over a wire gives `names == {'_STERM'}`.
  - `test_a_word_away_from_any_wire_names_nothing`.
- [ ] **Step 2: Run.** Expected: FAIL (`wire_nets` not defined).
- [ ] **Step 3: Implement.** Union-find over wire segments. Join on end-to-end within `tol`, an end on another segment's interior within `tol`, or both segments passing through a dot. Index the segments by a 5 pt grid.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.** `schread: wires into nets, named by their labels`

### Task 3: Parts and pins

**Files:** Modify `tools/schread.py`; test `tests/test_schread.py`.

**Interfaces:**
- Consumes: Tasks 1 and 2.
- Produces: `page_pins(segs, dots, words, page: int) -> dict[str, dict[str, PinAt]]`, where `PinAt = {'at': (x, y), 'page': int, 'net': int | None, 'nc': bool}`. `net` is an index into that page's `wire_nets` list. A reference word is `^[A-Z]{1,3}\d{1,4}[A-Z]?$`, and a pin stub is a `'pin'`-style segment with one end on a body.

- [ ] **Step 1: Failing tests.**
  - `test_a_pin_number_by_a_stub_is_that_pins_number`: a body rectangle labelled `U156`, a stub out of it with `'8'` beside it, and the stub's outer end on a wire gives `U156['8']` on that wire's net.
  - `test_nc_at_a_pin_marks_it_not_connected`: `'NC'` at a stub's outer end, with no wire there, gives `nc is True` and `net is None`.
  - `test_a_bus_label_is_not_a_pin_number`: the word `'D8'` lying on a wire next to stub `'8'` leaves pin 8 as the stub's own.
  - `test_units_of_one_part_merge`: two bodies, both labelled `U156`, with pins 1–3 and 4–6, give six pins under `U156`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement `page_pins`.** A reference belongs to the nearest body whose box, grown by 10 pt, holds the word. A number belongs to the nearest stub within 6 pt of the stub's body end.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.** `schread: part pins and NC marks`

### Task 4: Whole PDF, joined across sheets, cached

**Files:** Modify `tools/schread.py`; test `tests/test_schread.py`.

**Interfaces:**
- Consumes: Tasks 1–3, `pinouts.norm`.
- Produces: `read_pdf(pdf: str, sid: str, cache: str) -> dict[str, dict[str, list]]`: `{ref: {pin: [name, page, x, y]}}`. `name` is the net's normalised name (`pinouts.norm`), `'NC'`, or `''` for a net with no name and no other named net through an off-sheet join. The cache is `build/sch/<sid>-<sha12>-pins.json`.

- [ ] **Step 1: Failing tests.**
  - `test_same_name_on_two_sheets_is_one_net`: synthetic two-page input, `'_STERM'` on page 1 and `'~STERM'` on page 2, gives both pins the name `'_STERM'`.
  - `test_polarity_stays_apart`: `'STERM'` and `'_STERM'` give two names.
  - `test_a4000t_u156` (skipped when `sources/schematics/A4000T_R4.pdf` is missing): `U156['8'][0] == 'NC'`, `U156['9'][0] == 'GND'`, `R67['1'][0] == '_STERM'`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement `read_pdf`.** Reuse `schematics._words` for the words. A net with two different names is reported (stderr, with page and place) and named `''`, never one of the two.
- [ ] **Step 4: Run.** Expected: PASS, with the A4000T test running locally.
- [ ] **Step 5: Commit.** `schread: a whole schematic into pins and nets, cached`

### Task 5: Measuring against the answer key

**Files:**
- Create: `tools/schcheck.py`, `boards/a2000/sheet_check.yaml`, `boards/a4000/sheet_check.yaml`
- Test: `tests/test_schcheck.py`

**Interfaces:**
- Consumes: `read_pdf` (Task 4), `build/boards.json`.
- Produces: `measure(board: dict, sheet: dict, known: dict) -> dict` returning `{'named': int, 'pins': int, 'agree': int, 'mismatch': list[[ref, pin, sheet_name, board_name]], 'rate': float}`, where `rate = agree / (agree + unexplained mismatches)`. `sheet_check.yaml` holds `known: {'U5.3': 'why the board differs, with a source'}`; an entry without a source fails. Running `python tools/schcheck.py` writes `build/sch/check-<board>.txt` and the committed `sheet_bar.json` at the repo root (`{'A2000_R6': rate, 'A4000_Rb': rate, 'met': bool}`), with `met` true only when both rates are at least 0.995. It is committed, not built, because `convert.py` needs it before the answer-key boards are converted in the same run.

- [ ] **Step 1: Failing tests.**
  - `test_measure_counts_agreement`: a 4-pin toy, 3 agreeing and 1 not, gives a rate of 0.75.
  - `test_a_known_difference_does_not_count_against`: with that pin in `known`, the rate is 1.0.
  - `test_a_known_entry_without_a_source_fails`.
  - `test_pins_the_sheet_does_not_name_are_not_counted`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Compare names with `pinouts.norm`. Map GND, GROUND and the board's `power_nets` names to one another by `power_nets` in `board.yaml`.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Run on the real boards and sort every mismatch by hand.** Run `.venv/bin/python tools/schcheck.py`. Read `build/sch/check-a2000.txt` and `check-a4000.txt`. Each mismatch is either a reader error (fix the reader, go back to the task that owns it, with a test) or a board difference (add it to `sheet_check.yaml` with its source). Repeat until no mismatch is unsorted. Record both rates in the commit message.
- [ ] **Step 5b: Test that the committed bar is current.** Add `test_sheet_bar_matches_a_fresh_measure` to `tests/test_schcheck.py`: it recomputes from `build/boards.json` and the cached sheets, and fails if `sheet_bar.json` differs. It is skipped when the PDFs are missing.
- [ ] **Step 6: Commit** (including `sheet_bar.json`). `schcheck: the reader measured on the A2000 and A4000 replica (A2000 x%, A4000 y%)`

### Task 6: Rule (c) in the converter

**Files:** Modify `tools/amigapcb_board.py`; test `tests/test_amigapcb.py`.

**Interfaces:**
- Consumes: the sheet format from Task 4.
- Produces: `convert(path, meta, sheet=None, settle=False)`.
  - Each disputed entry gains a sixth element: `[name, page, x, y]` when the sheet names the pin, else `null`.
  - With `settle=True`, a disputed pin whose sheet name `S` matches (by `pinouts.norm`) a netlist name of at least one other pin its copper joins, where the sheet gives that pin `S` too, takes that net. It leaves `disputed` and goes into a new list, `from_sheet: [[ref, pin, page, x, y]]`.

- [ ] **Step 1: Failing tests.** Reuse the six-pin `S S G G '' X` fixture from `test_a_disputed_pin_records_every_name_its_copper_joins`.
  - `test_the_sheet_settles_a_pin_where_it_agrees_with_the_copper`: the sheet gives U1.1 and U2.1 `'S'`, `settle=True`, so U1.1 is on `S`, sits in `from_sheet`, and is gone from `disputed`.
  - `test_the_sheet_agreeing_with_the_netlist_only_does_not_settle`: the sheet gives U6.1 `'X'` (only its own netlist name), so it stays disputed with sixth element `['X', page, x, y]`.
  - `test_without_settle_the_sheet_only_annotates`: `settle=False` leaves every pin unsettled, with the sixth elements filled.
  - `test_a_pin_missing_from_the_sheet_is_null`.
- [ ] **Step 2: Run.** `.venv/bin/pytest -q tests/test_amigapcb.py`. Expected: FAIL.
- [ ] **Step 3: Implement.** Do the check inside `convert`, where `members` is known. Don't change a pin that isn't disputed.
- [ ] **Step 4: Run.** Expected: PASS (all of `test_amigapcb.py`).
- [ ] **Step 5: Commit.** `amigapcb: a disputed pin settled where the schematic agrees with its copper`

### Task 7: Wiring into the build

**Files:**
- Modify: `tools/convert.py` (the `amigapcb` branch), `tests/golden.json`, `HANDOFF.md`
- Test: `tests/test_export.py`

**Interfaces:**
- Consumes: `read_pdf` (Task 4), `sheet_bar.json` (Task 5), and `convert(..., sheet, settle)` (Task 6).
- Produces: every amigapcb board with a schematic set passes `sheet`. `settle` is `same_revision and bar['met']`. The board record gains `sheet_same_revision: bool` when it has a sheet.

- [ ] **Step 1: Failing test.** `test_settling_only_on_same_revision_boards` in `tests/test_export.py`: in `build/boards.json`, `from_sheet` appears only on `a4000t-r4` and `cd32-r3`, and only when `sheet_bar.json` says met. Every disputed entry of an amigapcb board with a schematic has six elements.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** `convert.py` reads `sheet_bar.json`; if it is missing, `met` is false. Then reconvert (`.venv/bin/python tools/convert.py`, about 4 minutes) and update `tests/golden.json`. Write it with `printf '{"boards_json_sha256": "%s"}'`, with no newline.
- [ ] **Step 4: Run.** `.venv/bin/pytest -q tests`. Expected: PASS.
- [ ] **Step 5: HANDOFF.** Update the data format lines for `disputed`'s sixth element, `from_sheet` and `sheet_same_revision`, the measured rates, and the counts of settled and suggested pins per board.
- [ ] **Step 6: Commit.** `convert: schematic answers on Chris's boards; settled on the A4000T and CD32 Rev 3`

### Task 8: What the viewer says

**Files:**
- Modify: `web/src/types.ts`, `web/src/panel.ts`, `web/src/main.ts` (pin hover line), `tools/test_viewer.py`
- Test: `web/src/panel.test.ts`

**Interfaces:**
- Consumes: the data from Task 7.
- Produces:
  - `Dispute` gains `sheet?: [string, number, number, number] | null`.
  - `BoardData` gains `from_sheet?: [string, string, number, number, number][]` and `sheet_same_revision?: boolean`.
  - `sheetText(d, ref, pin): string | null`.

- [ ] **Step 1: Failing tests (vitest), exact strings.**
  - Same revision, not settled: `disputeText` ends with ` The schematic (page 3) has it on GROUND: designed so, but the copper here goes elsewhere.`
  - Other revision: ` The schematic, for another revision (page 3), suggests GROUND.`
  - `NC`: ` The schematic (page 3) has it not connected.`
  - Settled: `sheetText` gives `On _STERM from the schematic (page 2), where it agrees with the copper; the netlist and copper disagreed here.`
- [ ] **Step 2: Run.** `cd web && npx vitest run src/panel.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.** The page reference opens the schematic at that page and spot, using the same call as a pin's "show on schematic" (`c1286b1`).
- [ ] **Step 4: Browser check.** In `tools/test_viewer.py`, `#board=a4000t-r4&part=U156&pin=9` shows `designed so, but the copper here goes elsewhere`. If settling is on, `#board=a4000t-r4&part=R67&pin=1` shows `from the schematic`.
- [ ] **Step 5: Run.** `cd web && npx vitest run && npx tsc --noEmit -p .`, then `.venv/bin/python tools/build.py`, then `tools/test_viewer.py` and `--serve`, in parallel. Expected: all pass.
- [ ] **Step 6: Spot check.** Check 20 settled A4000T pins by eye on the sheet, including U156.8, U156.9 and P652.21. List them in the PR body.
- [ ] **Step 7: Commit.** `viewer: what the schematic says about a disputed pin, with a link to the spot`
