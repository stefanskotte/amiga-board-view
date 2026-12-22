# MCP server: ask an agent about a board

Approved by the owner in chat, 22 December 2026.

## Why
A repairer should be able to ask their own agent "no video on RGB, but composite works" and get the parts worth checking, worked out from the board's real connections. A tester showed how useful this is for "where do I probe _STERM?".

## Goals
- A read-only MCP server at `https://amigainfo.com/mcp`, no login, on the existing Vercel project.
- Tools that answer from one board's netlist: find, look up, trace, and compare a dead path with a working one.
- "Connect your agent" on the site: one prompt to copy, and steps per client (Claude, ChatGPT, Codex, Cursor, VS Code, any other).

## Not goals
- No list of known faults (owner: not without a sourced knowledge base). It can be added as a tool later.
- No accounts, no stored questions, no writes, no AI on our side.

## Rules
- The server gives connections; the agent reasons. The instructions tell the agent to label causes as inference and to cite part and pin.
- Never guess a connection. A pin with no net is "unknown", a disputed pin says what the netlist and the copper each say. On copper-only boards every answer says a missing line is not proof of no connection.
- A trace says how it passed each part. Crossing a transistor, capacitor or unvalued filter is marked as such: the net beyond is a different net. It never crosses a chip, a supply rail, or a resistor pack whose wiring is not known.
- Every answer names the board, its source and licence, and links to the spot on the site.
- An unclear board ("A500") or signal is refused with the candidates, never picked silently.

## Approaches
- **Hosted on Vercel (chosen):** works with web clients (Claude, ChatGPT), nothing to install.
- Local package: does not work with web clients, and needs updating for each new board.
- Cloudflare Worker: as good, but a second place to deploy; the site is on Vercel already.

## Parts
- `web/mcp/`: `board.ts` (load, resolve board, pin and signal), `trace.ts` (trace, compare), `server.ts` (tools, prompt, instructions), `handler.ts` (HTTP). SDK `@modelcontextprotocol/server` 2.x, `createMcpHandler`: serves the 2026-07-28 protocol and older clients from one endpoint.
- `tools/build.py` writes slim boards (parts, pins, nets, names; no geometry) to `dist/api/_data/` and the Vercel config.
- `web/src/agents.ts`: the dialog's contents.
