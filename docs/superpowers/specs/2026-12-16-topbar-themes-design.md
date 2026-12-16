# Slim top bar, pop-out panel and themes (16 December 2026)

Status: built on branch `m12-topbar` (16 December 2026). Calls made while building, not decided by Stefan:
the part's Close keeps the panel open on the board overview (× closes the panel); after an import the Notes tab opens;
right-click no longer also follows the pin's signal; Chris's boards have no part values, so their parts say "no value listed".

## Why
Stefan: the controls take too much space from the board. The 232 px sidebar and the 320 px panel on the right leave the board
less than two thirds of a laptop screen. He also wants light and dark, a few themes to choose from, and not the current
yellow on black.

## Decided by Stefan
- One slim top bar (about 40 px) holds every control. No floating toolbars: "they are always in the way".
- The right panel stops being a column. It pops out over the board's right edge when there is something to show, and closes.
- Themes: light and dark, a few to choose from; the board drawing follows the theme.

## Approaches considered
1. Slim top bar plus pop-out panel (chosen).
2. Floating toolbar over the board (rejected: always in the way).
3. Everything in one drawer behind ☰ (rejected: slow for Top/Bottom and the view switch, which are used constantly).

## Design
### Top bar (computer)
`≡`-less single row, left to right: title (short, "ABV" mark plus name when there is room), board picker, Top/Bottom,
Board/Schematic/3D, search box (grows to fill), Layers menu, More menu (Clear, Copy link, About, Theme). Menus are daisyUI
dropdowns that open below the bar and close on Escape or a click elsewhere. The copper-layer strip stays where it is in the
board area.
### Pop-out panel
The existing `aside` (search results, part/net details, notes list, ports, Source and licence) becomes a panel 340 px wide
that slides over the board from the right, below the bar. It opens when the search box gets text, when a part, pad or net is
selected, or from a "Details" button in the bar; it closes with ✕, Escape (when nothing else claims it) or clearing the
selection. While it is open the board keeps its size (the panel covers it; nothing reflows). Schematic split view keeps its
two columns; the panel covers the right one the same way.
### Phone (≤760 px)
The bar keeps board picker, search and a ☰ that drops down the rest (as now). The panel becomes a bottom sheet, 45% high.
### Themes
- `data-theme` on `<html>`, set from `localStorage['abv-theme']`, else from `prefers-color-scheme` (follows system changes
  until the user picks one).
- Five themes, each a daisyUI theme plus a board palette: Dark (neutral grey, blue accent; default dark), Light (neutral,
  blue accent; default light), Slate (cooler dark, teal accent), High contrast (black, white, cyan), Green board (solder-mask
  green background, gold copper, white silk; dark controls).
- One `palette()` source in `web/src/theme.ts` that `render.ts`, `schemui.ts` and `three3d.ts` read: background, edge, silk,
  pads, vias, copper per layer, highlight colours, text and halo. Switching theme redraws, and rebuilds 3D materials.
- Highlight colours for selected nets keep enough contrast on both light and dark backgrounds.
- The old yellow/orange accent is removed everywhere.

### Part panel content (Stefan: "messy … hard to read"; a UX review of the live site, 16 December 2026)
Order of sections:
1. Header: `U400 · Paula (8364R7)`; the value cleaned of "IC, SM, LSI" style prefixes; side, mounting and pin count on a
   smaller second line; Close.
2. The part's note, if any, as a tinted full-width box with Edit; otherwise a ✎ Note button in the header.
3. Connectors with a port pinout: the pin diagram (fits the panel width, no sideways scroll) and the "differs" list.
4. Pins table, the main list: pin, signal, where it goes (`→ R400.2, C400A, C400B +1`), ✎ when the pin has a note.
   Clicking a pin opens that row in place, showing every other end (part, pin, part type) with Follow and Note buttons, so
   the answer is next to the pin clicked. On a connector the port table merges into this table (port name, board net, a
   differs flag), and runs of unused pins fold into one line.
5. Connected parts, grouped: ICs first, then connectors, then one collapsed row for passives; hovering or clicking a row
   marks the pins it shares. The power filter is the checkbox label "Include power and ground (GND, … hidden)".
6. Schematic link and source, collapsed.
Wording: one term, "no known connection"; "not connected" only where a source says so. Generated names (`N$…`, `Net-(…)`)
are grey and labelled unnamed. The search box clears when a part is opened another way; the status line follows.
### Notes
- On the board: a tag `✎ U400` beside the part (a ring round the pad for a pin note), in a colour no signal uses, a
  constant size on screen at every zoom; overlapping tags merge into a numbered badge.
- Top bar: `✎ 3` button with the count; it opens the panel's Notes tab: every note (part or pin, first line, date,
  overlay), sorted by reference or date; clicking one opens its part with the note shown. Keys `[` and `]` go to the
  previous and next note.
- ✎ badges on note-bearing parts in search results, Connected parts and pin rows. The panel has two tabs, Details and Notes.
- The note editor opens in the panel, not over the board.
- The unlabelled "Note" button in the board's bottom-right corner goes (Stefan: "a bit of a mystery"). Adding a note is
  "✎ Add note" in the bar's Notes menu, "+ Note" in a part's or pin's row, and right-click or `n` on the board. While it
  waits for a click the bar says "Click the board where the note goes · Esc cancels".

## Left to the builder
Exact palette values (checked for contrast against their background), icons, transition timing, test details.

## Superseded
The sidebar and icon rail (PR #13) go; the "sidebar position" idea is replaced by this.
