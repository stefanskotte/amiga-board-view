# MCP Server Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. The owner said to proceed, so this runs natively without a separate plan review.

**Goal:** A read-only MCP server at amigainfo.com/mcp that answers repair questions from board connections, and a "Connect your agent" dialog.

**Architecture:** Pure functions over the existing board model (`web/src/model.ts`, `through.ts`, `names.ts`) wrapped as MCP tools, bundled by Vite into one Vercel function beside the static site.

**Tech Stack:** TypeScript, `@modelcontextprotocol/server` 2.6, zod 4, Vite SSR build, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-22-mcp-server-design.md`

## Global Constraints
- Never guess a connection; unknown and disputed pins are reported as such.
- `dist/index.html` stays under 400 kB; the offline file stays one file that needs no network.
- Nothing floats over the board: the dialog opens from the top bar's More menu and the start page.
- Every answer names the board's source and licence.

## Review Focus
- An unclear board name ("A500", "A1200"): candidates, not a pick.
- A supply rail not in `power` (A600 `+VOUT`): must stop the trace, or red leaks into green.
- A disputed or unknown pin as the start: say so, no trace.
- A Sprint board (pads in file order): say pad numbers are not pin numbers.
- A signal with hundreds of pins (GROUND): capped, with the full count.

### Task 1: Board lookup (`web/mcp/board.ts`, test `web/mcp/board.test.ts`)
Produces `resolveBoard(index, q)`, `resolvePoint(m, q)` ("CN9.3", "CN9 pin 3", or a signal), `pinInfo(m, pad)`, `linkTo(id, state)`.
- [ ] Tests: ids and names resolve; "A500" throws listing A500+ and A500 Rev 8A; unknown pin says unknown; disputed pin says both sides; display names resolve to their net. - [ ] Implement. - [ ] `npm --prefix web test` passes.

### Task 2: Trace and compare (`web/mcp/trace.ts`, test `web/mcp/trace.test.ts`)
Produces `trace(m, start, {depth})` and `compare(m, dead, working, {depth})`.
- [ ] Tests on a small fixture and, when built, the A600: RGB (CN9.3-5) against composite (CN10.2) gives U12 on both; Q231 to Q233 on the dead paths only; `+VOUT` as a rail of the dead paths only; red does not reach green. - [ ] Implement. - [ ] Tests pass.

### Task 3: Server and build (`web/mcp/server.ts`, `handler.ts`, `vite.mcp.config.ts`, `tools/build.py`)
Tools: `list_boards`, `search_board`, `get_part`, `get_signal`, `trace_signal`, `compare_paths`; prompt `diagnose_fault`.
- [ ] Tests drive the handler with a 2026-07-28 and a 2025 client: list tools, call each, errors come back as tool errors. - [ ] `tests/test_build.py` checks the bundle, the data and the Vercel config. - [ ] Build.

### Task 4: Connect your agent (`web/src/agents.ts`, `web/index.html`, `web/src/main.ts`)
- [ ] Unit test on the snippets; browser checks: opens from More and the start page, copies the prompt, fits a phone, hidden in the offline file. - [ ] Implement.

### Task 5: Ship
- [ ] HANDOFF, README. - [ ] PR; the preview's `/mcp` answers a real client; merge on green; test live.
