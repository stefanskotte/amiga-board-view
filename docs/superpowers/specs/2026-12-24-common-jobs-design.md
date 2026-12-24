# Common jobs in the Repair start panel (design, 24 December 2026)

Approved by the owner, 24 December 2026. Idea from a tester ("a newbie feature": pre-selections per use case).

## Intent
A repair starts from what the board does (owner: "symptom driven is the best I think, because a board repair starts with diagnosing symptoms they exhibit"). Give a newcomer a few one-click starting points, without getting in the way of a seasoned repairer. Kept small on purpose (owner: "this more simple version, maybe I can find more matrixes with error finding to later boards and we can make something more wholesome later"). The full fault finder stays deferred (HANDOFF backlog).

## What
In the Repair panel's start state (the short guide shown when nothing is open, `web/src/panel.ts` "Click a pad, via or trace to follow its signal..."), under the guide, a "Common jobs" list with two headings. The "Common jobs" heading carries a small "Beta" pill (a rounded daisyUI badge in the theme's colours, readable in light and dark; title and aria text "Beta: we're still adding to this"), so visitors know it is evolving (owner, 24 December 2026).

Symptoms
- Black screen → the reset circuit: the reset signals (nets named RESET, _RESET, KBRST, RST and the like on that board) and every part on them.
- Green screen → chip RAM: the chip RAM chips, and for each, which data bits (D0..D31) it holds, from the netlist.
- Red screen → Kickstart ROM: the ROM chips and their signals.

Preservation
- Recap → every electrolytic capacitor (the data already marks electrolytics: `electrolytic` in tools/packages.py), with value and the plus end; opens as a tick list in Build mode so each can be ticked as it is replaced.
- Battery leak → the battery, and the tracks and parts nearest to it, closest first. Only on boards that have a battery.

Each entry = a symptom line + a board view:
- Symptom line: one sentence in our own words with a link to its source. Sources are linked and credited, never copied: the 1993 Amiga Troubleshooter by Ian Perry (https://erikarn.github.io/amiga/docs/Amiga_500-2000_Troubleshooter.pdf) and a citable reference for the power-up colour codes (red: ROM; green: chip RAM; and so on). An entry without a source does not ship. The source must be one whose terms allow linking.
- Board view: built only from that board's data (never guess a connection; unknown stays unknown), reusing existing machinery: follow signals, highlight/box parts (like "Parts on all signals"), hide the rest (like the pair view "Only these traces"), Build groups for the recap tick list.
- Where a board lacks what the view needs (e.g. no part values say which chip is the ROM/RAM; Chris's boards leave many blank; no battery), the entry is not listed on that board, or says "not known on this board" — never a guessed set. Which parts are ROM/RAM/battery comes from part values, chips/ roles, friendly names, or per-board data with a source; put the rule where it can be tested per board.

## Constraints
- Nothing new in the top bar or floating over the board. The list hides as soon as anything on the board is clicked or a part/signal opens (it is the start state). Seasoned users never need to see it.
- Leaving a job (clicking elsewhere, Escape, closing) returns to normal. Not remembered across loads; a link may carry the job if cheap, otherwise not.
- Works in 2D; in 3D where the existing hiding works (the pair view already hides parts in 3D).
- Offline file (file://) works.
- Desktop and phone: no regression; on a phone the list sits in the panel sheet like the guide.

## Approaches considered
1. Common jobs in the start panel (chosen by the owner): visible exactly when nothing is selected, gone on the first click.
2. A Beginner switch under More, off by default: invisible to experts, but newcomers would not find it.
3. A Jobs menu in the top bar: always reachable, but adds chrome for everyone.

## Left to the builder
Exact wording (owner's style: plain, short sentences), how each view is drawn, the per-board rules for ROM/RAM/battery/reset nets and their tests, the battery "nearest" radius/ordering, and which boards get which entries (report a table).
