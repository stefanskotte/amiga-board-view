# Milestone 4: Schematics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show the AmigaWiki schematic next to the board, highlight a part's reference and a signal's labels on the sheets, and go back from a sheet to the board.

**Architecture:** The build fetches each AmigaWiki PDF at a pinned SHA-256, converts every page to SVG with `pdftocairo -svg` (unchanged vectors), and writes the PDF's text layer (`pdftotext -bbox`) as a word index. The viewer loads a set's word index and one sheet at a time, matches words to the open board in a pure module, and draws highlights as an overlay above the unchanged sheet.

**Tech Stack:** Python 3.12, Poppler (`pdftocairo`, `pdftotext`), PyYAML, pytest; TypeScript, Vite, Vitest, Playwright with Chrome.

**Spec:** `docs/superpowers/specs/2026-12-15-amiga-board-explorer-design.md`, section 8.4 (schematics), 9 (public/private), 10 (milestone 4).

## Global Constraints

- AmigaWiki schematics are CC BY-NC-ND 3.0: shown unchanged, credit to amigawiki.org and the licence on every sheet, highlights only as an overlay.
- Never guess a connection: an exact text match on the same revision is a match; a normalised, bus or other-revision match is shown as **possible**, in a different style. Pin numbers are not highlighted.
- The PDFs are never committed (`schematics/` is ignored). The build downloads them from `https://www.amigawiki.org/dnl/schematics/<file>` and checks the SHA-256.
- The offline file stays one HTML file that works from `file://`; schematics are left out of it (size), and it says where to find them.
- Edit `web/`, never `dist/`. Commit as the GitHub no-reply address.

## Review Focus

1. A board part whose reference is also a signal name on the sheet (D12 the diode vs D12 the data line): must show as possible, never as a match.
2. A board of a different revision than its schematic (A500+ vs A500 Rev 6, A2000 6.2 vs Rev 6): every highlight is possible, and a banner says so.
3. Generated net names (`N$123`, `Net-(...)`) must never match anything.
4. A click on a sheet word that links to several board signals (a bus label) must offer the choice, not pick one.
5. The site without the schematic data (offline file, failed download): the pane says why, nothing breaks.

---

### Task 1: Schematic sets, fetch and conversion

**Files:**
- Create: `schematics.yaml` (the sets: id, title, file, url, sha256, licence, credit, credit_url, visibility)
- Modify: `tools/manifest.py` (`load_sets(root)`, board field `schematic: {set, same_revision, note?}`)
- Create: `tools/fetch_schematics.py` (to `sources/schematics/`, copies a local `schematics/<file>` when its hash matches, else downloads; fails on a hash mismatch)
- Create: `tools/schematics.py` (`parse_words(bbox_html) -> pages`, `convert(set, pdf, out)` writes `<out>/<id>.json` and `<out>/<id>/<n>.svg`, cached in `build/sch/<id>-<sha8>/`)
- Modify: `tools/export_data.py` (board meta gets `schematic`), `tools/build.py` (converts public sets into `web/public/data/sch/`, writes `sch/index.json`), CI (poppler-utils, fetch step, cache key)
- Test: `tests/test_schematics.py`

Set file: `{id, title, revision, licence, licence_url, credit, credit_url, pdf_url, pages: [{w, h, words: [[text, x0, y0, x1, y1]]}]}`, coordinates in PDF points rounded to 0.1, the same units as the SVG viewBox.

- [ ] Tests: `test_parse_words_pages_and_boxes`, `test_set_manifest_requires_fields`, `test_board_schematic_must_name_a_set`, `test_fetch_refuses_wrong_hash`, `test_link_counts` (every A4000 part reference is on its sheets; CI check).
- [ ] Implement, run `pytest tests -v`, commit.

### Task 2: Matching (pure, `web/src/schem.ts`)

**Interfaces — Produces:** `norm(name: string): string`, `bus(word: string): {base: string, lo: number, hi: number} | null`, `indexSet(set: SchSet, nets: string[], refs: string[], sameRev: boolean): SchIndex` with `parts: Map<string, Hit[]>`, `nets: Map<number, Hit[]>`, `links(page, i): {parts: string[], nets: [number, boolean][]}`; `Hit = {page, i, exact}`.

Rules: part refs match exact words; exact only when same revision and the word is not also a signal name. Signals: exact word = exact (same revision); `norm` equal = possible; bus range containing the board signal = possible. `norm`: upper case, leading `_ / ! * ~` removed, `(n)` and `_n` index joined to the name, `GROUND` -> `GND`. Generated names (`N$`, `Net-(`) and plain numbers never match.

- [ ] Tests in `web/src/schem.test.ts` for each rule and each Review Focus item 1–4.
- [ ] Implement, `npm --prefix web test`, commit.

### Task 3: Schematic pane (`web/src/schemui.ts`, `main.ts`, `index.html`)

- Header button **Schematic** opens a pane between board and panel with a draggable divider; under 1100 px the pane takes the board's place, with Board | Schematic switches.
- Pane: sheet picker (sheets with highlights marked), previous/next, pan and zoom (drag, wheel through `WheelZoom`, pinch), banner when revisions differ, credit and licence line on every sheet.
- Highlights: the open part's reference in the accent colour; each shown signal's labels in its colour; possible ones dashed. Opening a part jumps to its first sheet and centres the reference.
- Reverse: hover a linked word shows what it links to; a click opens the part or follows the signal; several candidates give a card to choose from, possible ones marked.
- Part panel: "On the schematic: sheet 3, 7"; signal list: the sheets of each signal.
- Links: `sheet=N` opens the pane on that sheet. Schematics without a board: picker group "Schematics only" (`#schematic=A600_R2&sheet=3`), pane full width, panel searches the sheet text.
- Offline file: the button explains schematics are on the website and links there.

- [ ] Browser checks in `tools/test_viewer.py` (served site only, plus the offline message): U152 opens sheet with a highlight over its word; a signal highlights its labels; clicking the reference on the sheet opens the part; A500+ shows the revision banner and only possible highlights; A600 standalone loads and searches; the credit line is on every sheet; phone layout switches.
- [ ] Docs: README, HANDOFF, About.
- [ ] Review (code and UX), fix, PR, CI, merge, live test.
