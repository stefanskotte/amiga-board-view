# Milestone 6: Port Pinouts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Every external port of the three boards, plus the internal floppy, IDE and power headers, can be opened as a face-on pinout. Each pin shows its signal with a cited source and the board's own net next to it. A check lists every pin where the two disagree.

**Architecture:** `pinouts/*.yaml` defines each port type once: connector, pins, signals and sources. `boards/<id>/pinouts.yaml` says which reference is which port, cites the schematic sheet it was checked against, and explains each known mismatch. `tools/pinouts.py` loads both, checks each pin against the board's nets and adds `ports` to the board's exported data. CI fails on a mismatch that has no explanation; every explained one is listed in the viewer. The viewer (`web/src/ports.ts`) draws the port in the side panel when its part is open, with an orientation switch that is always labelled. A pin in the drawing acts like the pin rows: it follows that pin's signal on the board.

**Tech stack:** Python 3 (PyYAML), TypeScript, SVG in the side panel, Vitest, pytest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-15-amiga-board-explorer-design.md` sections 2.5, 4, 8.6, 10.6.

## Global Constraints
- Never guess a connection. A pin's signal comes from a cited source (Amiga Hardware Reference Manual 3rd ed. Appendix E, read from the archive.org scan; the board's Commodore schematic sheet; the board's design files). If the OCR or the source is unclear, the pin is "not confirmed", never filled in from memory.
- Board data does not come from amigapcb.org, beavertail.co.uk or other PCB Explorer clones.
- The offline file works from `file://` with no network.
- The orientation of a drawing is always written next to it.

## Sources (read 2026-12-16)
- HRM: https://archive.org/details/amiga-hardware-reference-manual-3rd-edition, Appendix E, printed pp. 317-337. Clean in the OCR: game ports, external disk DB23, parallel DB25, internal disk 34-pin. Garbled: RGB video pins 13-23, serial pins 1-8 (not used for those pins).
- A4000 Rev B schematic (AmigaWiki set A4000_Rb): sheet 4 keyboard CN175 and power CN160, sheet 7 serial CN300, sheet 8 parallel CN350, floppy CN352 and CN351, sheet 9 audio, sheet 10 video CN450, sheet 15 IDE CN900, sheet 16 game ports CN975/CN976.
- A2000 Rev 6 schematic (A2000_R6) and A500 Rev 6 schematic (A500_R6); the A500+ remake's own KiCad schematic (SukkoPera Raemixx500) for the a500p board.

## Review Focus
1. Male against female: the face view of a female socket mirrors the male plug. A wrong mirror swaps every pin.
2. A pin the source leaves unclear must show as not confirmed, never as a signal.
3. A board net with an auto name (`Net-(CN9-Pad14)`, `N$39615`) is "no name on the board", not a mismatch and not a match.
4. A board where a connector has extra pads (shell, mounting: pads 0, 24-27) must not show those as pins.
5. The phone layout: the face drawing fits in the panel at 390 px.

---

### Task 1: Port definitions and board maps (data)
**Files:** create `pinouts/{game-db9,video-db23,floppy-db23,serial-db25,parallel-db25,keyboard-minidin6,keyboard-a500-header,audio-rca,floppy-34,ide-40,...}.yaml` (only those with a source), `boards/<id>/pinouts.yaml`.
- [ ] Each pin: `signal`, optional `desc`, `src` (keys into the file's `sources`), `nets` (names a board net may carry for it). Unclear pins: `signal: null` with `why`.
- [ ] Per board: `ports: {CN300: {port: serial-db25, checked: "<schematic sheet>"}}`, `known: {"CN300.9": "<explanation>"}`.

### Task 2: Loader and check (`tools/pinouts.py`, `tests/test_pinouts.py`)
**Produces:** `load_defs(root) -> dict`, `load_board(root, id) -> dict`, `check(board_json, board_map, defs) -> list[PortResult]`. Pin status: `agree`, `differ`, `noname`, `nopad`, `nc` (port says not connected, board has a named net: `differ`).
- [ ] Tests: auto names count as `noname`; a named net in `nets` is `agree`; an unlisted name is `differ`; shell pads (0, >N) are left out; the built boards have no unexplained `differ`; every `known` entry names a real differ (no stale notes).
- [ ] `export_data.py` adds `ports` to each board file; `convert.py` prints the mismatch list.

### Task 3: Viewer (`web/src/ports.ts`, `ports.test.ts`, `main.ts`, `index.html`)
**Produces:** `faceLayout(conn, view) -> {n, x, y}[]` (D-sub: male face row 1 left to right, female mirrored; "behind" mirrors the face); `renderPort(port, view, part)` SVG plus table.
- [ ] Tests: DB9 male face pin 1 top left, pin 5 top right, pin 6 bottom left; female face pin 1 top right; behind mirrors; DB25 rows 13/12; headers from pad positions.
- [ ] Opening a mapped part shows the port above its pin list; the switch says "Looking into the port" / "From behind (solder side)"; clicking a pin follows its signal; mismatches are listed under the drawing; a "Ports" list in the board info opens each port.
- [ ] Browser test: the A4000 CN300 drawing, its mismatch notes, a pin click, the orientation label, the phone width.

### Task 4: Docs, review, ship
- [ ] README and HANDOFF: the format, the sources, what is not covered (Zorro, CPU slot, 86-pin expansion, video slot: follow-up).
- [ ] Review subagent; fixes; PR; merge; live test.
