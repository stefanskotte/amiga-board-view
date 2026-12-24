# Common jobs: implementation plan (24 December 2026)

Design: `docs/superpowers/specs/2026-12-24-common-jobs-design.md`. Test first at each step.

## Sources (checked 24 December 2026, each loads and says what we link it for)
- The Amiga Troubleshooter, Ian Perry, 1993 (two-page chart, scanned): page 2 "Power up sequence" (ROM bad: red; memory bad: green), "Green screen" (Agnus, RAM on the board, Gary), "No power up (black screen)".
- Wikipedia, "Kickstart (Amiga)", section "Diagnostic test": red is a Kickstart ROM checksum error, green the lower chip RAM (not always the RAM), black no video or the CPU not running.
- LinuxJedi, "Amiga 4000 Repair: This one was just weird" (23 June 2025): a black screen traced to the reset lines (_RESET, _CPURST, _KBRST).
- Hackaday, "Amiga 2000 emergency repair" (8 July 2018): the A2000's battery is known to leak; the leak damaged nearby chips and sockets.
- Hackaday, "Serious repair work on the Amiga 600" (5 February 2020): electrolytic capacitors tend to leak over the years and corrode traces and parts; a recap.

Linked and credited, never quoted. The sentences are ours.

## Steps
1. `web/src/jobs.ts` (pure, vitest `jobs.test.ts`): the sources, the five jobs, and the per-board rules:
   - reset: nets whose shown name, with its sheet path and leading `_ ~ - /` taken off, is RESET or RST with an optional KB, IO, CPU, FPU, BUS or CC in front (and `_` or `-` between); not on cards (A4091 family) or the A2386 (a PC). Parts: every part on those nets.
   - chip RAM: parts whose proven chip role (`chips.on`) is a DRAM, or whose value names one, with a pin on a chip-RAM data line (a net named DRD with a bit number). Bits from those net names. Parts on the DRD lines whose job the data does not say are listed as such.
   - ROM: the proven 16-bit Kickstart ROM roles (27C400, 27C800), or a value or friendly name saying Kickstart ROM or 27C400/27C800/27C160. Signals: their nets, without power.
   - recap: electrolytics as the data marks them (body kind `can` or `radial`, tools/packages.py), value and the plus pad (from the body's plus vector; "not known" when the data has none).
   - battery: a part BT/BAT, or a value saying battery, NiCd or Varta. Nearby parts: any part whose box is within 20 mm of the battery's box, closest first.
   A job with nothing found is left out, with the reason (for the report table).
2. `web/src/jobsui.ts`: the start-panel list (with a Beta pill) and an open job's panel (sentence, source links, the parts, Close).
3. `main.ts` (small, separate): a `job` state; the start state appends the list; an open job sets `st.pair` (nets in colour, parts kept, view 1 hides the rest, works in 3D) and `st.shared` (boxes); any click, Escape, a signal or part opening, a board or mode change ends it. Recap switches to Build and opens a recap group (`BuildUI.focus`), closed with the group.
4. `render.ts`: an optional ring for the battery's radius.
5. test_viewer: the list shows on the start panel with Beta; gone after a board click; each job draws (pair nets / parts / hidden); Recap opens Build with the tick list; Escape leaves. Screenshots to the scratchpad.
6. HANDOFF.md, help text, PR.
