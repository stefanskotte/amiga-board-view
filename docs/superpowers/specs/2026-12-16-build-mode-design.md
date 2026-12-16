# Build mode: a parts checklist with a locator you cannot miss (16 December 2026)

## Why
Stefan: people build new Amiga boards (ReAmiga and other remakes) over many evenings. They need a categorised list of
the parts that they can tick off as they place them, kept between sessions, and the board must show where each part
goes. Earlier locators of this kind were known for a weak highlight: the part is hard to find on a dense board. Repair
stays the default; building is a mode you switch to.

## Decided by Stefan
- A mode switch in the top bar: Repair | Build (approach A below).
- One row per value group, such as "100nF × 38", with a +/− fold-out that lists each part to tick off.
- Groups are ordered low parts first.
- Boards without values (Chris's ten) are best effort: grouped by type for now, filled in later if the data turns up.
- The highlight seen in the spike (screenshots of 16 December 2026): the rest of the board fades, parts to place are
  filled in the theme's colour, ticked parts turn grey with a ✓, crosshairs run through the chosen part, arrows on the
  edges point at parts off screen, and a bar names how many are on the other side.

## Calls made after the builder check (Stefan: "run with it")
- Progress stores, per part, when it was last ticked or unticked; the latest wins across tabs and on import. Reset
  unticks every part with the time of the reset. So an untick or a reset never comes back from another tab or an
  older export.
- Value words are matched as whole tokens, case ignored, in this priority: connector words (Connector, Conn, Header,
  Jumper, Switch, Battery, Fuse), sockets and networks (Socket, Network, Array, SIP, PLCC, DIP), electrolytic and
  tantalum (Elec, Tant, Alum), ferrites and filters (Ferrite, Filter, Fitter, EMI, Inductor, or a value in µH), diodes
  (Diode, LED, 1N…, BAT…), resistors (Ohm, Ω, Resistor, a value like 4K7 or 10K), capacitance, crystals (MHz,
  Crystal, Oscillator). The first match decides. Then the prefix. Then Other.
- Capacitance: pF, nF, µF/uF with or without F, and bare forms like 100p, 10n, 4.7u. Below 10 µF it is a small
  capacitor unless marked electrolytic or tantalum; 10 µF and up is stage 7. This orders the list; it never claims a
  connection.
- Through-hole parts are visible from both sides: drawn on either side and never counted in "more on the other side".
- Switching to Build clears the chosen part, pin and followed signals; side and 2D/3D stay. In build mode `part=` in the
  link names the chosen part. Back in Repair, nothing from Build is carried over.

## Goals, non-goals, anti-goals
- Goals: find every part of a group at a glance on any board, at any zoom, in every theme; keep progress per board
  between visits; work on a phone at the bench.
- Non-goals: ordering parts (no shops, prices or stock), pick-and-place files, editing the parts list, guessing values
  the data does not have.
- Anti-goals: a highlight that can be missed (a thin outline, a short flash); a value or part type invented to fill a
  gap; progress lost on reload; a floating toolbar over the board.

## Approaches
- **A. Mode switch in the top bar (chosen).** Build changes both the panel and the board: the panel shows the checklist,
  the board drops signal colours and connection lines and shows the build highlight, and a click on a part means "this
  part" rather than "show its connections".
- B. A third tab in the panel. Less to learn, but the board would not know you are building, so clicks would still open
  pins and connection lines. Rejected.
- C. A separate page or printout. Loses the live locator. Rejected.

## The switch and the link
- A two-button group Repair | Build in the bar, after Board/Schematic/3D. On a phone it stays in the bar's first row.
- The link records it: `mode=build`, and with a group open `group=<key>`. Repair is the default and is not written.
- Build works in 2D and 3D. In 3D the boxes of the open group are coloured, other boxes are greyed, ticked boxes are
  grey with a ✓ label, and a click on a box picks it as below. The crosshairs, the edge arrows and the fade are 2D only.
- The Schematic button still works in build mode: picking a part reveals it on the schematic as it does now.

## The checklist (the panel's first tab, named Build in build mode)
- Top: "Placed 212 of 590" with a progress bar; switches "Hide placed groups" and "This side only"; a menu with
  Export progress, Import progress and Reset progress (Reset asks first and says it cannot be undone).
- Then one heading per stage, then the groups of that stage. A group row: +/−, the value as the data gives it,
  "× count", "placed/total", and a box that ticks or unticks every part of the group (with a count of what changes).
- Opening a group (+) highlights it on the board and lists its parts: a tick box, the reference, the side
  ("top", "bottom", "through-hole"), and ✎ if the part has a note. Only one group is open at a time; opening another
  closes the first. Hovering a part row puts the crosshairs on it; clicking the row centres the board on it and makes
  it the chosen part.
- A fully placed group shows ✓ and folds; with "Hide placed groups" it disappears.
- Search in the bar works as now; in build mode a part result opens its group and chooses the part.

### Grouping
- The key is the part's value text exactly as the data has it, after trimming. Parts with the same value in a different
  package share a group when the data does not say the package; the A4000 values include the package, so there they
  split. This is said once in the panel's help line.
- Parts with no value are grouped by type only: "Resistors, value not in the data × 213". This applies to all of
  Chris's boards. The heading says where values could come from (the schematic parts lists, a backlog item).
- Not parts to place, listed at the end in a folded "Not placed (holes, test points)" group and not counted in the
  progress: mounting holes and test points. They are recognised by reference prefix `MT`, `H`, `TP`, `FID` or a value
  containing "MountingHole", "TestPoint" or "Fiducial".

### Stages (low parts first)
The type of a part comes from its value text first and its reference prefix only when the value says nothing.
Prefixes are not reliable on these boards: `E251R` is a resistor, `E403` a capacitor, `EC456` a 100 pF EMI capacitor.
1. Resistors: "Ohm", "Ω", "Resistor", a bare value like 4K7 or 10K with an R-prefix part, or prefix `R`.
2. Ferrites, EMI filters and inductors: "Ferrite", "Filter", "EMI", "Inductor", "uH", or prefix `FB`, `L`, `EMI`.
3. Diodes: "Diode", "LED", 1N…, BAT…, or prefix `D`.
4. Small capacitors: a capacitance (pF, nF, or µF up to 1) that is not marked electrolytic or tantalum, or prefix `C`
   with no value.
5. ICs, sockets and resistor networks: prefix `U`, `IC`, `XU`, `RP`, or "Socket", "PLCC", "DIP".
6. Transistors, regulators, crystals and oscillators: prefix `Q`, `VR`, `X`, `Y`, `OSC`, or "MHz".
7. Electrolytic and tantalum capacitors: "Elec", "Tant", "Alum", or a capacitance of 10 µF or more.
8. Connectors, headers, jumpers, switches, batteries, fuses: prefix `CN`, `J`, `JP`, `P`, `SW`, `S`, `BT`, `F`, `FS`.
9. Other: anything not matched. Shown, never dropped.
A group's stage is the stage of its parts; a group whose parts fall into different stages goes into the earliest one.
The rules live in one function with a table of tests, one per example above and one per board's odd prefixes.

## The board in build mode
- With a group open: everything else fades (the theme background over the board at about 78% opacity). Each part of
  the group on the visible side is filled with the theme's first highlight colour, outlined in the theme's text colour,
  at least 16 px across whatever the zoom, and labelled with its reference below. Where labels would overlap, the
  later one is left out until you zoom in. Ticked parts are grey with "✓ ref". Parts still to place are drawn after
  ticked ones, so a ticked part never hides an unticked neighbour.
- The chosen part (hovered or clicked row, or clicked on the board) gets crosshairs: dashed lines across the whole
  view through its centre, stopping short of the part. When chosen it pulses three times (outline growing and fading,
  about 1.5 s), then stays outlined thickly.
- Parts of the group outside the view get an arrow on the nearest edge, pointing at them.
- Parts on the other side: a bar at the bottom left, "57 more on the bottom: flip to see"; clicking it flips.
- With no group open the board is drawn normally, without signal colours or connection lines, and placed parts are
  faintly marked grey so progress is visible at a glance.
- Clicking a part on the board: its group opens (if it was not open) and the part becomes the chosen one, scrolled
  into view in the list. Clicking the chosen part again ticks or unticks it. Right-click and `n` still add notes.
- Keys in build mode: Space ticks or unticks the chosen part; `[` and `]` go to the previous and next unplaced part of
  the open group, centring the board on it; Escape closes the group.
- Notes keep working and are drawn above the build highlight.

## Progress
- Stored in this browser per board, in localStorage under `abv-build:<board id>`: `{ format: 1, board, at: { ref: [ticked 0|1,
  time] } }`. Written at once on every tick. A board whose part list no longer has a stored reference keeps it in the
  file but does not count it.
- Two tabs on the same board merge on write, like notes do.
- Export progress saves `<board>-build-<date>.json`; import merges (a part placed in either is placed). A file for
  another board is refused by name, as notes do.
- If the browser cannot store (private mode), the panel says so once and suggests Export.

## Phone
- The checklist is the bottom sheet; a group's parts list scrolls inside it. The bar at the bottom left of the board
  moves above the sheet. Tapping a part on the board picks it; a second tap ticks it; a long press does nothing new.

## Tests the builder must add
- Unit: the stage rules (table above, every example), grouping (exact value text, the no-value fallback, not-placed
  items), progress storage (write, merge, import refused for another board), the drawing order (ticked before
  unticked).
- Browser: the switch and `mode=build` in the link; opening a group fades the board (sample a pixel outside the group
  darker than in repair mode) and every part of the group on the visible side is drawn inside the view or has an edge
  arrow; ticking a part survives a reload; the other-side bar flips; a Chris board groups by type and says the values
  are not in the data; phone layout fits.

## Left to the builder
- Exact colours beyond "the theme's first highlight colour" and grey for placed; the pulse's look; the wording of help
  lines; how the 3D boxes are recoloured.
- Whether `[`/`]` in build mode replaces the note keys or the note keys move to Shift+[ and Shift+] (pick one, say
  which in the panel help).
