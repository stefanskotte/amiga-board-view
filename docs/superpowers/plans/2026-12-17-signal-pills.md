# Signal Pills Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The chosen signals show as pills with one signal open at a time, and a missing part value reads "no value listed" with an explanation.

**Architecture:** Pure helpers in `web/src/panel.ts` (`openSignal`, `valueLabel`, `NO_VALUE_WHY`, `pills`); `main.ts` keeps the open signal (`openN`) and passes it to `renderList`. CSS in `web/index.html`.

**Tech Stack:** TypeScript, vitest, Playwright checks in `tools/test_viewer.py`.

**Spec:** docs/superpowers/specs/2026-12-17-signal-pills-design.md

## Global Constraints

- Missing value text: `no value listed`. Explanation: `This board's data gives no value for this part. Check the marking on the part or the schematic.`
- Words only: no data changes, nothing guessed.
- Pills keep the order chosen (oldest first), at most 8. `st.sel` is newest first, so pills are `[...sel].reverse()`.
- The open signal is not written to the link.

## Review Focus

- Removing the open signal by clicking its trace on the board (not the ×): the most recent other signal opens. Test in Task 1 (`openSignal` falls back).
- A link with 3 signals: the most recently chosen (sel[0]) is open. Browser check in Task 3.
- Switching board clears signals: no stale open signal. Covered by `openSignal` returning null for an empty list.
- Theme change recolours pills (they read `s.c` on each render). Covered by render reading `sel`.
- Phone width: pills wrap, nothing overflows sideways. Browser check in Task 3.

---

### Task 1: Pure helpers

**Files:** Modify `web/src/panel.ts`; Test `web/src/panel.test.ts`

**Interfaces:**
- Produces: `openSignal(sel: Selected[], open: number | null): number | null`; `valueLabel(v: string): Node` (a greyed span with `title = NO_VALUE_WHY` when `cleanValue(v)` is empty, else a text node); `NO_VALUE`, `NO_VALUE_WHY` string constants.

- [ ] Test `openSignal`: kept when still chosen (`openSignal([{n:3},{n:5}], 5) === 5`); falls back to `sel[0].n` when not (`openSignal([{n:3},{n:5}], 9) === 3`, and `null` open → 3); empty → `null`.
- [ ] Run `npx vitest run src/panel.test.ts`: FAIL (not exported). Implement. PASS.

(`valueLabel` builds DOM; vitest runs in node here, so it is checked in the browser in Task 3.)

### Task 2: Pills, one open, and the label everywhere

**Files:** Modify `web/src/panel.ts` (`renderList`, `renderPart` chips, `value`, star rows, search rows), `web/src/main.ts` (`openN`, `toggle`, hover tip, `say` texts, star tip), `web/index.html` (pill CSS).

**Interfaces:**
- `renderList(out, m, query, sel, act, notice, open: number | null)`; `PanelActions.openSignal?(n: number): void`.
- `pills(m, sel, act, open: number | null): HTMLElement` (`div.pills`, `button.pill[aria-pressed][data-n]` with swatch, name, count and a `×` button `aria-label="Remove <name>"`); `open === null` in the part view (remove only).

- [ ] `main.ts`: `openN` set to `n` when `toggle` adds; `openSignal` action sets `openN` and re-renders; `renderList` gets `openSignal(st.sel, openN)`.
- [ ] Spoken texts use `no value listed`.
- [ ] `npx tsc --noEmit -p .` clean; `npx vitest run` passes.

### Task 3: Browser checks

**Files:** `tools/test_viewer.py`

- [ ] With 5 signals on a4000: 5 pills, exactly one `aria-pressed="true"` (the last chosen); only its pin rows shown; clicking another pill switches; × removes and the newest left opens; the panel's scroll height is below one signal's rows + 200 px.
- [ ] A part without a value (a CD32 / amigapcb board) shows `no value listed` with the explanation as its title.
- [ ] Phone (390 px): pills wrap, `scrollWidth` of the panel equals its `clientWidth`.
- [ ] `tools/build.py`, then `test_viewer.py` offline and `--serve`: all passed. Commit.
