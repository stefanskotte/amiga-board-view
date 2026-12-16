# Milestone 3: Star View Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (Stefan chose native execution for milestone 2; same here). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When a part is open, lines go from it to every other part it shares a known signal with, weighted by how many, with a grouped list beside them; plus smooth mouse-wheel zoom (backlog item Stefan attached to this milestone).

**Architecture:** Power and ground nets are named per board in `board.yaml` and exported as indices. A pure `star.ts` computes the destinations from the model; `render.ts` draws the lines in screen space; `panel.ts` lists them. A pure `WheelZoom` in `view.ts` turns wheel notches into an eased zoom.

**Tech Stack:** as milestone 2 (Python tools, Vite + TypeScript, Vitest, Playwright).

**Spec:** `docs/superpowers/specs/2026-12-15-amiga-board-explorer-design.md`, sections 8.3 (net classes), 8.5 (star view), 13 (smooth wheel zoom).

## Global Constraints
- Never guess a connection. Lines come only from nets in the source design. Pads with no net draw nothing and are counted: "n pins are not connected in the source design".
- Power and ground are left out by default, with a switch to include them. The list says which ones are left out, by name. Which nets are power is written by hand per board (`power_nets` in `board.yaml`), never inferred from the name. Export fails if a listed name isn't on the board.
- Selecting a single pin narrows the star to that pin's net, even when it is a power net (the person chose it).
- The offline file still works from `file://`. Pad counts stay 5458 / 4268 / 7674.
- Dashed means "on the other side", as for tracks today.

## Review Focus
1. A part whose every pin is power or unconnected (a capacitor): the list must say why there are no lines, not look broken.
2. Star for every part on every board equals an independent computation from the JSON (browser test cross-check, Python side).
3. Switching boards, going Back, opening another part from the list, or following a link resets the pin narrowing; a stale pin from another part is never used.
4. Hovering a star line must not steal the pad tooltip; a pad under the cursor wins.
5. Wheel: a trackpad (many small `deltaY` or `ctrlKey` pinch) stays immediate; a mouse notch eases; `deltaMode` 1 and 2 are scaled; zoom limits still hold.

---

### Task 1: Power nets in the data
**Files:** `tools/manifest.py` (OPTIONAL `power_nets: list`), `tools/export_data.py`, `boards/*/board.yaml`, `web/src/types.ts` (`power?: number[]`), `tests/test_export.py`, `tests/test_manifest.py`.
- Test: `test_power_nets_exported` – a4000 `power` names are exactly `GND +5V +12V -5V -12V +5V_USER +12V_USER -12V_USER`; a500p `GND VCC GNDA +12V -12V VDDA`; a2000 `GND +5V +12V -5V -12V GND_AUDIO +5V_USER +12V_USER -12V_USER`.
- Test: `export` raises `ValueError` naming the board and the net when a listed name is missing.
- Test: manifest rejects `power_nets` that isn't a list of text.
- Board file keeps `format: 1` (the field is additive and optional).

### Task 2: Star and wheel logic
**Files:** create `web/src/star.ts`, `web/src/star.test.ts`; modify `web/src/view.ts`, `web/src/view.test.ts`, `web/src/fixture.ts`, `web/src/url.ts`, `web/src/url.test.ts`.
- `star(m: Model, p: PartM, o: { power: Set<number>; withPower: boolean; pin?: PadM | null }): Star` with `Star { dests: { part: PartM; nets: number[] }[]; unconnected: number; left: number[] }`. Dests sorted by net count desc, then natural ref. `left`: power nets of the part (or pin) that were left out. `unconnected`: in-scope pads with `net < 0`.
- `centre(p: PartM): [number, number]`, `weight(n: number): number` (screen px, 1.5 at 1, growing with sqrt, capped at 8), `hitLine(s: Star, from: PartM, v: Viewport, x, y, tol = 5)`: the nearest dest whose segment is within `tol` px, or null.
- `WheelZoom`: `add(x, y, deltaY, deltaMode, ctrl, H)`: ctrl or small pixel deltas (|d| < 40, mode 0) return an immediate factor; otherwise accumulate a target in log space. `step(dt): [x, y, f] | null` eases (time constant 40 ms) and returns null when done. Factor per pixel 0.0016 (ctrl 0.01) as today; mode 1 × 16 px, mode 2 × H.
- `LinkState.pin?: string`, `#…&pin=12`, written only with a part.
- Tests: fixture gets a second IC sharing A1 and GND with U1; star of U1 without power → [R5 (A1), U2 (A1, B2?)] as built; with power adds CU1 via GND; pin narrowing; `left` names GND; unconnected counted on R5; ties sorted naturally; hitLine near/far; WheelZoom sums to the notch's full factor, stops, and passes trackpad deltas straight through; hash round-trip with pin.

### Task 3: Star in the viewer, smooth wheel, browser tests, docs
**Files:** `web/src/render.ts`, `web/src/panel.ts`, `web/src/main.ts`, `web/index.html`, `tools/test_viewer.py`, `README.md`, `HANDOFF.md`.
- Draw (screen space, after highlights, before labels): source part box in the accent colour; one line per dest, width `weight`, accent at 0.7 alpha, dashed when the dest is on the other side (not through-hole), white for the hovered dest; a dot at each dest centre.
- Panel, part view: "Connected parts (N)" heading; checkboxes "Show lines" (on) and "Include power and ground"; the left-out names ("Left out: GND, +5V"); narrowing line "Pin 12 (_AS) only" with "All pins"; rows "U300  Gary · 14 signals" that open that part; hovering a row highlights its line; the unconnected count; the no-lines explanation.
- Pin rows and canvas pad clicks on the open part narrow the star to that pin. Links carry `pin`.
- Canvas hover: pad first, then a star line → tooltip "U152 → U300 (Gary): 14 signals" with up to 12 names.
- Wheel goes through `WheelZoom`, driven by `requestAnimationFrame`.
- Hook: `star()` returns `{from, dests: [[ref, n]...], unconnected}` for the open part; `starOf(ref, withPower)` for the cross-check.
- Browser checks: cross-check every part on every board against Python; U152 opens with lines and a list; the power switch adds parts; a pin row narrows and `pin=` appears in the hash; a `#part=…&pin=…` link narrows; Back clears; hovering a line shows the tooltip; a capacitor explains why there are no lines; one wheel notch zooms in steps over several frames to exp(-0.16).
- Docs: About keys/help text, README feature list, HANDOFF state.

### Task 4: Review and ship
- Fresh code reviewer and UX reviewer (most capable model) on the branch; fix Important findings test-first; ledger minors.
- PR, CI green, browser test against the preview, report to Stefan; merge only on his go.
