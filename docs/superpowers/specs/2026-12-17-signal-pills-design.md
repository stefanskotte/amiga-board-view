# Signal pills and the missing-value label

Short design (a small change). 17 December 2026.

## Why

A community repairer's feedback on Discord (credited anonymously; Stefan adds names at the end):
- With more than three or four signals chosen, the panel needs a lot of scrolling, because every chosen
  signal lists all its pins (up to 400 rows each), all open at once. They asked for the signals as coloured
  pills in one place, with each signal's list behind a fold-out or hover.
- They asked what "Value Unknown" means. It reads like a fault, but it only says the board's data has no value
  for that part (most of Chris's boards have none).

## Approaches

- **A. Pills, one signal open at a time (chosen by Stefan).** A row of pills; the pins of one signal show
  below it. Clicking another pill switches. No scrolling past other signals; works the same on a phone.
- B. Pills over a stack of folded sections. Several can be open together, which brings the scrolling back.
- C. Pins in a hover over each pill. Dropped: no hover on touch screens, and a pop-up of up to 400 pins is unwieldy.

## Design

**Pills (signal list, no search typed).**
- A row of pills at the top of the panel, one per chosen signal, in the order chosen: colour swatch, name,
  pin count, and × to remove. They wrap; 8 signals (the limit) fit in two rows at the panel's usual width.
- Exactly one signal is open. Its pill is marked (filled, `aria-pressed="true"`). Below the row: its schematic
  sheets link (as now), then its pin rows (as now: part, pin, side, value; click goes to the pin).
- A newly chosen signal opens. Removing the open one opens the most recently chosen of those left.
  Clicking a pill opens it. Which one is open survives redraws but is not put in the link (my call: the link
  already holds the signals; the open one defaults to the last).
- Pill text is the signal name; generated names (N$123) stay greyed with "(unnamed)", as elsewhere.

**Pills in the part view.** The part view already shows the chosen signals as small chips with ×. It uses the
same pill look (my call: one component, one look). There they only remove; no signal opens inside a part.

**The missing-value label.**
- Everywhere a part has no value (pin rows, search results, hover tip, the star list, the part header, the
  spoken text) it says **"no value listed"**, greyed, the wording the part header already uses.
- Hovering it, or its title for screen readers, says: "This board's data gives no value for this part. Check
  the marking on the part or the schematic." (my call on the wording).
- Nothing is guessed: this changes words only, never data.

## Not in this change

- Filling in values (that is the parts-from-PDFs backlog item).
- Build mode's checklist (it already explains missing values in its own note).

## Checks

- vitest (`panel.test.ts`): pills render one per signal; one open; open follows add, remove and click; the
  missing value reads "no value listed" with the explanation as its title.
- Browser (`tools/test_viewer.py`): with 5 signals chosen, the panel's scroll height stays under one open
  signal's list plus the pill rows; clicking a pill shows that signal's pins; × removes; phone width wraps the pills.
