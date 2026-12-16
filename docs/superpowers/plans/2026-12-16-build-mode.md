# Build mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Repair | Build switch; in Build the panel is a checklist of value groups (low parts first) whose parts you tick, saved per board, and the board shows the open group with a highlight that cannot be missed.

**Architecture:** Pure logic in two new modules (`build.ts`: types, stages, groups, drawing order; `progress.ts`: stored ticks), tested with vitest. `render.ts` gains a build pass drawn from `DrawState.build`. A new `buildui.ts` renders the checklist into the panel. `main.ts` owns the mode, clicks and keys; `three3d.ts` recolours boxes.

**Tech Stack:** TypeScript, Vite, vitest, canvas 2D, three.js, Playwright checks in `tools/test_viewer.py`.

**Spec:** `docs/superpowers/specs/2026-12-16-build-mode-design.md`

## Global Constraints
- The output stays one HTML file that works from `file://` with no network (CLAUDE.md).
- Never guess: a part without a value is grouped by type and says "value not in the data"; holes and test points are not counted.
- Nothing floats over the board except what the spec names (the other-side bar, edge arrows, crosshairs); no new toolbars.
- Repair mode must behave exactly as today; every existing check in `tools/test_viewer.py` still passes.
- Colours come from `pal` (`theme.ts`); no hard-coded colours in drawing code.
- Storage key `abv-build:<board id>`, value `{ format: 1, board, at: { ref: [0|1, time] } }` (latest wins).
- Link: `mode=build`, `group=<key>`; Repair writes neither.

## Review Focus
1. A board whose parts share a value across stages (e.g. "100nF" on both a C and an E part): the group goes in the earliest stage and lists every part.
2. Ticking in two tabs at once: neither tab loses the other's ticks after a reload.
3. A group with every part on the other side: the board shows only the other-side bar, the list still works, the bar flips.
4. Switching board while in Build: the new board opens in Build with no group open and its own progress.
5. Parts of zero size or a single pad (`MT` holes are excluded, but one-pad parts exist): still drawn at least 16 px.

---

### Task 1: Stages and groups (`build.ts`)

**Files:**
- Create: `web/src/build.ts`
- Test: `web/src/build.test.ts`

**Interfaces:**
- Produces:
  - `type Stage = 1|2|3|4|5|6|7|8|9` and `const STAGES: Record<Stage, string>` (names as in the spec: "Resistors", "Ferrites, filters and inductors", "Diodes", "Small capacitors", "ICs, sockets and resistor networks", "Transistors, regulators and crystals", "Electrolytic and tantalum capacitors", "Connectors, jumpers and switches", "Other").
  - `stageOf(ref: string, value: string): Stage`
  - `notPlaced(ref: string, value: string): boolean`
  - `interface Group { key: string; label: string; stage: Stage; refs: string[]; noValue: boolean }`
  - `groupParts(parts: { ref: string; val: string }[]): { groups: Group[]; skipped: string[] }` — groups sorted by stage, then by label (natural order); refs in natural order. Key: trimmed value, or `type:<stage>` when there is no value; label for no value: `<stage name>, value not in the data`.
  - `drawOrder<T extends { ref: string }>(parts: T[], placed: Set<string>): T[]` — placed first, then unplaced.

- [ ] **Step 1: Write the failing tests** — one `it` per spec example:
  `stageOf('E251R','68Ohm')===1`, `stageOf('R5','4K7')===1`, `stageOf('E403','100p')===4`, `stageOf('EC456','Capacitor, SM, MLC, NPO, 100pF (1206)')===4`, `stageOf('ER176','Fitter, Ferrite, SMT (1206)')===2`, `stageOf('C900',"Capacitor, SM, Elec. Alum. 47uF 16V 'D'")===7`, `stageOf('C1','22uF')===7`, `stageOf('C2','1uF')===4`, `stageOf('C4','4.7uF 16V')===4`, `stageOf('C5','4.7u')===4`, `stageOf('C6','10n')===4`, `stageOf('X1','LEDCONNECTOR')===8`, `stageOf('RP1','Resistor network')===5`, `stageOf('U5','')===5`, `stageOf('RP401','')===5`, `stageOf('Y1','28.63636MHz')===6`, `stageOf('CN11','')===8`, `stageOf('C3','')===4`, `stageOf('ZZ1','thing')===9`, `stageOf('D1','1N4148')===3`;
  `notPlaced('MT1','')`, `notPlaced('H2','MountingHole_Pad')`, `notPlaced('TP9','')`, `!notPlaced('MTR1','10K')` is not required — instead `!notPlaced('R1','10K')`;
  `groupParts` on `[R2 10K, R10 10K, E5 10K, C1 100nF, E9 100nF, C7 '', C8 '', MT1 '']` gives groups `10K` (stage 1, refs R2,R10,E5 natural order → E5,R2,R10), `100nF` (stage 4, refs C1,E9), `type:4` (label "Small capacitors, value not in the data", noValue true, refs C7,C8) and `skipped ['MT1']`, in that order;
  a value whose parts fall in stages 4 and 1 lands in stage 1;
  `drawOrder` puts placed parts first and keeps order within each half.
- [ ] **Step 2: Run** `npm --prefix web test -- build` — Expected: FAIL, module not found.
- [ ] **Step 3: Implement** `build.ts`. Follow the spec's "Calls made after the builder check": token rules in the stated priority, then prefix, then Other; capacitance below 10 µF is stage 4 unless marked electrolytic or tantalum.
- [ ] **Step 4: Run** the same — Expected: PASS.
- [ ] **Step 5: Check against real boards**: a throwaway node script over `dist/data/*.json` prints, per board, the count per stage and the parts in stage 9. Read it: stage 9 must not hold obvious resistors or capacitors. Fix rules (adding a test for each) until it doesn't. Record the counts in the ledger.
- [ ] **Step 6: Commit** `git add web/src/build.ts web/src/build.test.ts && git commit -m "Build mode: stages and value groups"`

### Task 2: Stored progress (`progress.ts`)

**Files:**
- Create: `web/src/progress.ts`
- Test: `web/src/progress.test.ts`

**Interfaces:**
- Consumes: `KV` from `notes.ts`.
- Through-hole parts count on both sides everywhere (Task 4 and 5).
- Produces: `class Progress { constructor(board: string, kv: KV | null); saved: boolean; has(ref): boolean; set(ref: string, on: boolean): void; setMany(refs: string[], on: boolean): void; count(refs: string[]): number; reset(): void; export(): string; import(text: string): { added: number }; }` — every write re-reads storage and merges (a ref placed in either copy stays placed, unless reset or unticked here, which wins by later time: store `placed[ref] = time` and `removed[ref] = time`). `import` throws `Error('These are build notes for board <id>, not <this>.')` for another board.

- [ ] **Step 1: Tests**: tick survives a new `Progress` on the same KV; two instances on one KV each tick a different ref, both refs stored; untick in one after tick in the other → unticked; `setMany` and `count`; `reset` clears; `export` then `import` into an empty KV restores; import of another board's file throws with both ids in the message; `kv` null → `saved === false`, still works in memory; a KV whose `setItem` throws → `saved === false` after the first write.
- [ ] **Step 2: Run** — Expected FAIL. **Step 3: Implement.** **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `"Build mode: progress kept per board"`

### Task 3: The link

**Files:** Modify `web/src/url.ts`; Test `web/src/url.test.ts`
**Interfaces:** `LinkState` gains `mode?: 'build'; group?: string`. `parseHash` reads `mode=build` (anything else ignored) and `group` (only with mode=build); `formatHash` writes them after `view`.
- [ ] Tests: round trip with mode and group; `mode=repair` and `group` without mode are dropped; an existing link without mode is unchanged. Run FAIL, implement, run PASS, commit `"Build mode: mode and group in the link"`.

### Task 4: The build pass in `render.ts`

**Files:** Modify `web/src/render.ts`, `web/src/view.test.ts` or new `web/src/render.test.ts` for pure helpers.
**Interfaces:**
- `DrawState` gains `build: BuildDraw | null` with `interface BuildDraw { refs: Set<string> | null; placed: Set<string>; chosen: string | null; pulse: number | null }` (`refs` null = no group open; `pulse` = start time in ms).
- Exports `buildBar: [number, number, number, number] | null` (the other-side bar's screen box from the last paint, for clicks) and pure `edgePoint(x, y, W, H, m = 18): [number, number, number]` (clamped point and angle) and `minBox(l, t, r, b, min = 16)`.
- In build mode `paint` skips signal colours (`sel`) and the star; with `refs` null it greys placed parts faintly; with a group it draws as the spec says, in `drawOrder`; returns `true` (keep animating) while a pulse runs (1.5 s).
- [ ] Tests for `edgePoint` (a point left of the view → x = 18, angle π) and `minBox` (a 4 px box grows to 16 around its centre). Run FAIL → implement → PASS.
- [ ] Implement the pass from the spike (`spike-build` branch, `drawBuild`), adding: unplaced drawn last, pulse, crosshairs only for `chosen`, the bar box exported. Notes are drawn after it.
- [ ] Commit `"Build mode: the board highlight"`

### Task 5: The checklist (`buildui.ts`) and the mode in `main.ts`

**Files:** Create `web/src/buildui.ts`; modify `web/src/main.ts`, `web/index.html`, `web/src/search.ts` only if needed.
**Interfaces:**
- `class BuildUI { constructor(h: BuildHost); open(board: string, m: Model): void; render(box: HTMLElement): void; group: Group | null; chosen: string | null; openGroup(key: string | null): void; choose(ref: string | null, centre: boolean): void; tick(ref: string): void; step(d: 1 | -1): void; draw(): BuildDraw }` with `interface BuildHost { model(): Model | null; go(o: PartM): void; render(): void; draw(): void; say(t: string): void; toast(t: string): void; syncHash(): void; noted(ref: string): boolean }`.
- `main.ts`: `mode: 'repair' | 'build'`; the bar group `#mrep`/`#mbld` (aria-pressed) after the Schematic button; in build mode the Details tab is labelled Build and shows `BuildUI.render`, star and `sel` drawing are off, board click → `BuildUI` (first click chooses and opens the group, second on the chosen part ticks), the other-side bar click flips; keys Space, `[`, `]`, Escape as the spec says (Ruling for the spec's open point: in build mode `[`/`]` step parts; note stepping stays on `[`/`]` in repair mode only, said in the panel help). Search: in build mode a part result opens its group and chooses it. Changing board keeps the mode, no group open.
- [ ] Browser checks first (Task 7 lists them), run them failing, then implement until they pass.
- [ ] Commit `"Build mode: the checklist and the switch"`

### Task 6: 3D

**Files:** Modify `web/src/three3d.ts`, `web/src/main.ts`.
**Interfaces:** `Host3D.state()` already returns `DrawState`; `three3d` reads `state().build`: with a group, its boxes `pal.sel[0]`, placed `pal.noteOther`, others greyed (`pal.mask`); clicks on a box call `h.openPart(o)`, which `main.ts` routes to `BuildUI.choose` in build mode.
- [ ] Browser check: in 3D with a group open, `window.__abv.d3()` reports the coloured box count equal to the group's unplaced parts on that board. Implement, pass, commit `"Build mode: 3D colours"`.

### Task 7: Browser checks, docs

**Files:** Modify `tools/test_viewer.py`, `HANDOFF.md`, `README.md` (one line).
- [ ] Checks (written before Task 5's code, run failing):
  - Build switch on → `mode=build` in the link, panel shows "Placed 0 of N".
  - Open the A4000 0.1µF group: `group=` in the link; a pixel well away from the group is darker than the same pixel in repair mode; every unplaced part of the group on the visible side is inside the view or `window.__abv.buildArrows()` counts it.
  - Tick C102 in the list, reload: still ticked; "Placed 1 of N".
  - Click a part on the board twice: chosen, then ticked.
  - Space ticks the chosen part; `]` chooses the next unplaced one.
  - A group with parts on the bottom: clicking the other-side bar flips to the bottom.
  - `a500-r8a` in build mode: a group label contains "value not in the data".
  - Phone 390×844: build panel fits (`scrollWidth <= 390`), the other-side bar is above the sheet.
  - Repair mode after leaving Build: signal colours and the star work as before (existing checks cover it).
- [ ] HANDOFF: a "Build mode" section (what, storage key, stage rules file, link keys). Remove the backlog line for the locator.
- [ ] Full run: `npm --prefix web test`, `.venv/bin/pytest tests`, `tools/test_viewer.py` and `--serve`, `tools/check_public.py`. Commit `"Build mode: checks and docs"`.
