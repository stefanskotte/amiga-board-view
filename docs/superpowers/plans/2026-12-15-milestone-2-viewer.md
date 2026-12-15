# Milestone 2: New Viewer at Parity, Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the hand-written `viewer/shell.html` with a small TypeScript app that does everything today's viewer does. The site loads one board at a time, links can point at a board and part, licences link to their texts, and the offline single file still works.

**Architecture:** Python exports one data file per board plus an index into `web/public/data/`. A Vite + TypeScript app with no framework, built as one inlined `index.html`, fetches `data/index.json` and then the chosen board. A post-build step writes the offline copy with all board data embedded, and the app reads embedded data when it's present. The pure logic (model, viewport, hit-testing, search, URL state) lives in DOM-free modules with Vitest tests. Rendering and UI are checked in a real browser by the existing pad-click test, which must keep its exact counts.

**Tech Stack:** Vite 8, TypeScript 7, vite-plugin-singlefile 2.3, Vitest 5, Canvas 2D; Python 3.12 (existing tools), Playwright with Chrome.

**Spec:** `docs/superpowers/specs/2026-12-15-amiga-board-explorer-design.md` (sections 4, 5, 8.3, 8.8, 8.9, 10 item 2)

## Global Constraints

- Feature parity with `viewer/shell.html` at commit `3141782`. The parity list is in Task 4; nothing on it may be dropped.
- Never guess a connection: a pad with net `-1` shows "not connected", exactly as today. There is no new inference.
- Every board shows its kind, credit, licence (now a link to the licence text), source link, schematic link when present, and note when present.
- The offline file works from `file://` with no network. The site works under any path prefix: relative URLs only, `base: './'`.
- No board data file over 3 MB gzip-compressed (spec 8.3).
- Pad-click test counts must equal today's exactly: A4000 5458, A500+ 4268, A2000 7674, with 0 bad.
- Colours, layout and wording stay as today unless a task says otherwise. The redesign comes later.
- Commits use the GitHub no-reply address (repo git config). Merge locally, never with GitHub's web merge.
- Edit `web/`, never `dist/`. Node 24, `npm ci` with a committed lockfile.

## Review Focus

1. **Offline file opened from disk.** `fetch` of local JSON fails under `file://` in Chrome. Expect the offline copy to read the embedded data and never fetch. Pinned by `test_viewer.py` running the offline file from `file://` (Task 5).
2. **A shared link to a board or part that doesn't exist** (`#board=a3000` or `#part=U999`). Expect the first board to open with a short notice, and no crash or blank page. Pinned by `parseHash` tests (Task 2) and a browser check (Task 4).
3. **Switching boards quickly** while a large board is still downloading. Expect the last choice to win and never a mix of two boards. Pinned by `latestOnly` tests (Task 2).
4. **A board without a schematic or note** (A500+). Expect the info panel without those lines, and no "null" text. Pinned by a browser check (Task 4).
5. **Keyboard and touch:** `f`, `0`, `/`, pinch and wheel zoom work as before, and keys are ignored while typing in search. Pinned by a browser check for the keys (Task 4). Pinch is checked by hand on a tablet before merge (Task 6).

---

### Task 1: Per-board data export with licence links

**Files:**
- Create: `tools/export_data.py`, `tools/licences.py`, `tests/test_export.py`
- Modify: `.gitignore` (add `web/public/data/`)

**Interfaces:**
- Consumes: `load_boards` (milestone 1), `build/boards.json`.
- Produces:
  - `web/public/data/index.json`, a list in manifest order of `{id, name, kind, credit, licence, licence_url, source_url, schematic_url, note, bytes}`. `source_url` is the URL of the layout's source. `schematic_url` and `note` are `null` when absent. `bytes` is the board file's size.
  - `web/public/data/<id>.json`, which holds `{format: 1, id, nets, tracks, vias, polys, parts, outline}` with the same values as that board's entry in `boards.json`.
  - `tools/licences.py`: `LICENCE_URLS: dict[str, str]` and `licence_url(name: str) -> str`, which raises `KeyError` naming the licence when it's unknown.
  - `export(root: str, out: str) -> list[dict]` in `export_data.py`, which returns the index.

Licence URLs:
- `GPL-3.0` and `GPL-3.0-or-later`: https://www.gnu.org/licenses/gpl-3.0.html
- `CC BY-NC-SA 4.0`: https://creativecommons.org/licenses/by-nc-sa/4.0/
- `CC0`: https://creativecommons.org/publicdomain/zero/1.0/
- `CC BY-NC-ND 3.0`: https://creativecommons.org/licenses/by-nc-nd/3.0/

- [ ] **Step 1: Write the failing tests** in `tests/test_export.py`. Skip them if `build/boards.json` is missing.
  - `test_index_in_manifest_order`: the ids are `['a4000','a500p','a2000']`.
  - `test_index_links`: a4000 `licence_url` is the GPL URL and `source_url` is `https://github.com/Acill/A4000RevB`. a500p has `schematic_url is None` and `note is None`.
  - `test_board_file_matches_boards_json`: for each board, the file minus `format` and `id` equals the `boards.json` entry minus `id, name, kind, src, lic`.
  - `test_board_files_under_3mb_gzipped`: `len(gzip.compress(bytes)) < 3_000_000`.
  - `test_unknown_licence_fails`: `licence_url('Mystery 1.0')` raises `KeyError` with `Mystery 1.0` in the message.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_export.py -q`. Expected: FAIL, the module doesn't exist.
- [ ] **Step 3: Implement** `licences.py` and `export_data.py` (its `__main__` writes to `web/public/data/`). Write the JSON compactly, as `convert.py` does.
- [ ] **Step 4: Run** `.venv/bin/pytest tests -q`. Expected: all pass, including the existing golden and build tests.
- [ ] **Step 5: Commit** with message `Export one data file per board with licence and source links`.

### Task 2: Web app scaffold, data loading and link state

**Files:**
- Create: `web/package.json`, `web/package-lock.json`, `web/tsconfig.json`, `web/vite.config.ts`, `web/index.html` (markup and CSS ported from `shell.html` lines 1–24, without the data script), `web/src/types.ts`, `web/src/data.ts`, `web/src/url.ts`, `web/src/data.test.ts`, `web/src/url.test.ts`

**Interfaces:**
- Produces, in `types.ts`:
  ```ts
  export type Pad = [pin: string, x: number, y: number, w: number, h: number, angle: number, shape: 0 | 1, layer: 0 | 1 | 2, net: number]
  export type Part = [ref: string, value: string, side: 0 | 1, pads: Pad[], outlines: number[][]]
  export interface BoardData { format: 1; id: string; nets: string[]; tracks: [number, number[], number[], number[], number[]][]; vias: [number, number, number, number][]; polys: [number, number, number[]][]; parts: Part[]; outline: number[][] }
  export interface BoardMeta { id: string; name: string; kind: string; credit: string; licence: string; licence_url: string; source_url: string; schematic_url: string | null; note: string | null; bytes: number }
  ```
- Produces, in `data.ts`: `loadIndex(): Promise<BoardMeta[]>` and `loadBoard(id: string): Promise<BoardData>`. Both read `window.ABV_DATA` (`{index: BoardMeta[], boards: Record<string, BoardData>}`) when it's defined, and otherwise fetch `data/index.json` or `data/<id>.json` relative to the page. Also `latestOnly<T>(): (p: Promise<T>) => Promise<T | typeof STALE>`, which wraps loads so that only the most recent call resolves with data and earlier ones resolve to `STALE`.
- Produces, in `url.ts`: `interface LinkState { board?: string; part?: string; signals?: string[] }`, `parseHash(hash: string): LinkState`, and `formatHash(s: LinkState): string`, using the form `#board=a4000&part=U152&signal=_KBRST&signal=A12`, URI-encoded and round-tripping exactly.
- `vite.config.ts`: `base: './'`, `plugins: [viteSingleFile({ removeViteModuleLoader: true })]`, `build.outDir: '../dist'`, `emptyOutDir: true`, `publicDir: 'public'`. The `scripts` are `dev`, `build` and `test` (`vitest run`).

- [ ] **Step 1: Scaffold** with `npm create`-free manual files and `npm i -D vite@8 typescript@7 vite-plugin-singlefile@2 vitest@5`. Expected: `npm run build` produces `dist/index.html` with no `<script src=`.
- [ ] **Step 2: Write the failing tests.**
  - `url.test.ts`:
    - round-trip of `{board:'a4000',part:'U152',signals:['_KBRST','A(31:0)']}`;
    - `parseHash('')` gives `{}`;
    - `parseHash('#board=a3000')` gives `{board:'a3000'}`, because validation happens in main;
    - unknown keys are ignored.
  - `data.test.ts`:
    - with `globalThis.ABV_DATA` set, `loadBoard('x')` resolves to the embedded board and `fetch` is never called (stub `fetch` to throw);
    - `latestOnly`: two loads where the first resolves after the second give `STALE` for the first and data for the second.
- [ ] **Step 3: Run** `cd web && npm test`. Expected: FAIL, the modules are missing.
- [ ] **Step 4: Implement** `data.ts` and `url.ts`.
- [ ] **Step 5: Run** `cd web && npm test`. Expected: all pass.
- [ ] **Step 6: Commit** with message `Scaffold the viewer app: data loading and link state`.

### Task 3: Board model, viewport, hit-testing and search (pure logic)

**Files:**
- Create: `web/src/model.ts`, `web/src/view.ts`, `web/src/hit.ts`, `web/src/search.ts`, their `*.test.ts` files, and `web/src/fixture.ts` (a hand-made board: two parts, one rotated pad, one through-hole pad, one via, one track on each outer layer, one net `-1` pad).

**Interfaces:** each is a port of the named `shell.html` function with the same numbers. Bucket size 500, slop 4 px (12 for touch), and so on.
- `model.ts`: `buildModel(b: BoardData): Model`, a port of `prep()` without `Path2D`.
  ```ts
  interface PadM { part: PartM; n: string; x: number; y: number; w: number; h: number; a: number; round: boolean; L: 0|1|2; net: number }
  interface PartM { ref: string; val: string; side: 0|1; bb: [number,number,number,number]; pads: PadM[]; th: boolean }
  interface NetM { pins: PadM[]; vias: [number,number,number,number][] }
  interface Model { data: BoardData; parts: PartM[]; nets: NetM[]; grid: Map<string, PadM[]>; box: [number,number,number,number] }
  ```
- `view.ts`: `class Viewport { k; ox; oy; side: 0|1; W; H; toScreen(x,y); toBoard(X,Y); fit(box, margin=.94, maxK=1e9); zoomAt(X,Y,f); setSide(s) }`, porting `sx`, `toS`, `toB`, `fit`, `zoom` and `setSide`. The zoom clamp is [.005, 3]. `setSide` keeps the board point at screen centre-x fixed.
- `hit.ts`: `hitPad(m: Model, v: Viewport, X, Y, slop=4): PadM | null` and `hitTrack(m: Model, v: Viewport, X, Y): number` (a net index or -1), porting `hit()` and `trackHit()`.
- `search.ts`: `search(m: Model, q: string): { parts: PartM[]; signals: [string, number][]; more: boolean }`, porting `list()`'s filter and sort: an exact ref first, then refs starting with the query, then natural order, with signals in natural order and at most 80 of each.

- [ ] **Step 1: Write the failing tests.**
  - `model.test.ts`: the fixture's part bbox includes the rotated pad's extent; a net's `pins` lists pads from both parts; the grid key of a pad's centre holds that pad; `box` covers the outline.
  - `view.test.ts`: `toBoard(toScreen(p)) == p` on both sides; `fit` centres the box; `setSide(1)` keeps the centre point; zoom stays inside the clamp.
  - `hit.test.ts`: a click at each fixture pad's centre on a side where it's visible returns that pad; a bottom-only pad is not hit from the top; a via click returns its net; a near-track click returns the track's net; empty space returns null / -1.
  - `search.test.ts`: the query `u1` puts `U1` before `U10` and before `CU1`; matching is case-insensitive on ref and value; `more` is true past 80.
- [ ] **Step 2: Run** `cd web && npm test`. Expected: FAIL.
- [ ] **Step 3: Implement** the four modules.
- [ ] **Step 4: Run** `cd web && npm test`. Expected: all pass.
- [ ] **Step 5: Commit** with message `Port board model, viewport, hit-testing and search with tests`.

### Task 4: Rendering, panel and interaction at parity

**Files:**
- Create: `web/src/render.ts` (`Path2D` caches per model and `paint(ctx, model, view, state)`, porting `paint()`), `web/src/panel.ts` (the search list, signal list, part view and info panel, porting `list()`, `part()` and the info part of `load()`), `web/src/main.ts` (wiring, pointer, wheel and keys, hash sync, test hook)
- Modify: `tools/test_viewer.py`

**Parity list** (all must work as in `shell.html`):
- board picker;
- Top/Bottom with `aria-pressed`;
- the Other side, Inner tracks, Copper areas, Outlines and Labels toggles with the same defaults;
- Fit board and Clear traces;
- search over parts, values and signals: 80 limit and its notice, exact-ref-first ordering;
- up to 8 highlighted signals in the same 8 colours, with the oldest dropped first;
- a signal pin list sorted naturally, capped at 400;
- part view with Back and a clickable pin list ("not connected" for net -1);
- hover outline and tooltip;
- click a pad, via or track to toggle its signal;
- drag to pan, wheel zoom, pinch zoom;
- keys `f`, `0` and `/`, ignored while typing in inputs;
- a 3.5 s flash on jump;
- labels: part refs (≥26 px) and pin numbers (≥13 px);
- dashed lines for other layers;
- the default help text;
- the info panel.

**New behaviour:**
- The info panel has the licence as a link (`licence_url`), "Source" as a link (`source_url`), the schematic link when present and the note when present.
- The URL hash is updated on board change, part view and signal toggle. On load the hash is applied. An unknown board falls back to the first board with the notice "Board <id> not found; showing <name>." in the panel. An unknown part or signal is ignored.
- While a board loads, the panel shows "Loading <name>…" and canvas input is ignored. Loads go through `latestOnly`.

**Test hook:** `window.__abv = { boards: () => BoardMeta[], load(id): Promise<void>, model: () => Model, view: () => Viewport, setSide(s), hitPad(X,Y), redraw() }`, always present. It is tiny and documented as the test interface.

- [ ] **Step 1: Update `tools/test_viewer.py`** to drive `window.__abv`. It loops over boards via `load(id)`, places each pad at the canvas centre by setting `view().k = .6` and `ox`/`oy`, and calls `hitPad(W/2, H/2)`. Assert exact counts `{a4000: 5458, a500p: 4268, a2000: 7674}` and 0 bad. Keep the `_KBRST` search check (`#out` starts with `_KBRST (4 pins)` after clicking the first result). Add these checks:
  - opening `#board=a2000` shows the A2000;
  - opening `#board=a3000` shows the first board and the notice;
  - the A500+ info panel has no "Schematic" link and contains no "null";
  - the a4000 info panel has `a[href="https://www.gnu.org/licenses/gpl-3.0.html"]`;
  - pressing `f` toggles the Bottom `aria-pressed`, and typing `f` in search doesn't.
- [ ] **Step 2: Run** `cd web && npm run build && cd .. && .venv/bin/python tools/export_data.py && .venv/bin/python tools/test_viewer.py --serve`. Expected: FAIL, since `__abv` is missing and the page is still the scaffold.
- [ ] **Step 3: Implement** `render.ts`, `panel.ts` and `main.ts`, porting function by function from `shell.html`.
- [ ] **Step 4: Run** the same command. Expected: `all passed` with exact counts. Also run `cd web && npm test`: all pass.
- [ ] **Step 5: Check by eye** with `npx vite preview` (or `--serve`). Each board, top and bottom, should look like the live site side by side. Take screenshots of both into the workspace and compare.
- [ ] **Step 6: Commit** with message `Viewer at parity: rendering, panel, interaction, links in the address`.

### Task 5: Offline file, one build command, CI

**Files:**
- Create: `tools/make_offline.py`
- Modify: `tools/build.py` (replaced: it runs `export_data.export`, `npm --prefix web run build`, `make_offline`, and writes `dist/vercel.json`), `tests/test_build.py`, `tests/golden.json` and `tests/test_golden.py` (keep the `boards.json` hash only), `.github/workflows/ci.yml`, `README.md`, `CLAUDE.md`, `HANDOFF.md`
- Delete: `viewer/shell.html`

**Interfaces:**
- `make_offline(dist: str, data: str) -> str` writes `dist/Amiga-Board-View.html`: `dist/index.html` with `<script>window.ABV_DATA=…</script>` inserted before the first `<script`, with `</` escaped as today. It returns the path.
- After `build.py`, `dist/` contains: `index.html`, `data/index.json`, `data/<id>.json`, `Amiga-Board-View.html` and `vercel.json`.

- [ ] **Step 1: Write the failing tests** in `tests/test_build.py`, replacing the milestone 1 ones:
  - `test_site_has_per_board_data`: the files above exist;
  - `test_index_html_has_no_embedded_data`: `ABV_DATA` is absent and the file is under 300 KB;
  - `test_offline_file_embeds_every_board`: `ABV_DATA` is present and every id from `index.json` appears;
  - `test_vercel_config_pins_frankfurt` (kept);
  - `test_named_amiga_board_view` (kept, against both HTML files).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_build.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `make_offline.py` and the new `build.py`. Delete `viewer/shell.html`. Drop `dist_html_sha256` from the golden test, keeping the `boards.json` hash.
- [ ] **Step 4: Update CI:**
  - add `actions/setup-node` pinned to a commit SHA with `node-version: 24` and an npm cache on `web/package-lock.json`;
  - add `npm --prefix web ci` and `npm --prefix web test` before the Python build;
  - the viewer step runs `test_viewer.py --serve` (the site) and `test_viewer.py` (the offline file, via `file://…/dist/Amiga-Board-View.html`, now its default URL).
  
  Lint with `actionlint`.
- [ ] **Step 5: Update the docs:**
  - commands in `README.md` and `CLAUDE.md` (`npm --prefix web ci` once; `.venv/bin/python tools/build.py` builds everything);
  - "Edit `web/`, never `dist/`";
  - the data format section in `HANDOFF.md` points at `web/src/types.ts`.
- [ ] **Step 6: Run** `.venv/bin/python tools/check_public.py && .venv/bin/python tools/build.py && .venv/bin/pytest tests -q && npm --prefix web test && .venv/bin/python tools/test_viewer.py --serve && .venv/bin/python tools/test_viewer.py`. Expected: all pass, with exact pad counts on both runs.
- [ ] **Step 7: Commit** with message `One build for site and offline file; per-board data; CI runs web tests`.

### Task 6: Ship

- [ ] **Step 1:** Push the branch `m2-viewer`. Check that `git log --format=%ae origin/main..m2-viewer` shows only the no-reply address. Open a PR with `gh pr create`. Expected: `check` and `deploy` green, and a preview comment.
- [ ] **Step 2:** Run `test_viewer.py <preview URL>`. Expected: `all passed` with exact counts. Open the preview on a tablet or phone and pinch-zoom (Review Focus 5). Record the result in the PR.
- [ ] **Step 3:** After Stefan's go-ahead, merge locally (`git checkout main && git merge --ff-only m2-viewer && git push`), never on the GitHub website. Run `test_viewer.py https://amiga-board-view.vercel.app/`. Expected: `all passed`.
- [ ] **Step 4:** Update `HANDOFF.md` ("Milestone 2 done; next: milestone 3, star view"). Commit and push.
