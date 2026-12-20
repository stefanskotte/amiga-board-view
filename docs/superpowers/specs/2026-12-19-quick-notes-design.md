# Quick notes at the pointer, flags in 2D and 3D

Owner, 19 December 2026: notes "easily accessible in both 2d and 3d", "easy to add notes on components or in any point on
the board", "maybe raise a small flag in 3d view and something similar in 2d", "it should be seamless to just follow
traces, put notes down, move on etc - the flow should not be hindered by clicking menus and so on". After the design
comparison (three options, A Quick note, B Bench log, C Status flags): "I agree, A, then adding C's 1/2/3 status keys as
the small second step." and "its perfectly fine for the editor to sit over the board while you type - its in flow as I
mentioned, so thats a good solution." Later the same day: "if you created a note, then mistakenly took the wrong pin, it
would be super helpful if you could move it's attachment with a drag after. This would avoid any issue where you have to
retype your note".

The UX audit behind this (requirements R1 to R25) found: no way to start a note in 3D, notes painted into the 3D board
texture (tiny, under part bodies), the editor always in the side panel (it replaced the followed signal's pin list), the
visible "Add note" anchoring a click on a pin to a board spot, no move, no undo, a tap on a note next to a pin opening the
pin, and "overlays" nobody could explain.

Step 1 (this design, milestone 49) is option A. Step 2 (milestone 50) adds the status keys and is described at the end.

## Adding a note: point, N, type, Enter
- The target is what is under the pointer: a pin if on a pad, a part if on its body (2D: inside the part, away from its
  pins; 3D: the body), otherwise a bare board spot. Never a pin click anchored to a spot.
- Gestures, the same in 2D and 3D:
  - `N` with the pointer over the board. `Shift+N` over a pin takes its part, `Alt+N` forces a board spot. With the
    pointer off the board, `N` notes the chosen pin, else the open part, else the spot in the middle of the view.
  - Double-click (mouse). The first click of the pair still acts (it may follow a signal); a double-click puts that back
    and opens the card, so a double-click never changes the followed signals.
  - Long-press on touch (500 ms; a second finger or a move of more than 8 px cancels it).
  - Right-click in 2D stays an extra way in (3D keeps right-drag for panning). "Add note" under More stays as a menu
    fallback: the next click opens the card for whatever was clicked, with the same target rules.
- A small card opens at the target, over the board ("its perfectly fine for the editor to sit over the board while you
  type"). It is a card, not a toolbar: it closes itself on save. Its header says what it is attached to: "Note on U5
  pin 6 · _CC_ENA", "Note on U5", "Note on a board spot · near C69".
- Typing starts at once. Enter saves, Shift+Enter is a new line, Esc cancels. An empty note is never saved. Text typed
  and cancelled is offered back by an Undo on the toast, so Esc never asks a question.
- The side panel is never switched or changed by writing a note: the followed signals, the open part and its star stay
  as they were. After saving, the keyboard goes back to the board: 0 clicks to carry on with the trace.
- The card places itself next to the target, inside the board area, never over the target point itself.

## Flags
- Every note is a flag: a dark pennant with a flag icon and a short label (pin number, part name, or the first words of
  a spot note) on a thin stem whose foot is a ring on the exact point it is attached to (the pad, the part's top, the
  spot), so a note on the wrong pin is easy to see.
- 2D: a short stem (14 px). 3D: a longer stem (26 px), drawn on a layer over the 3D scene: always on top, above tall
  part bodies, facing the viewer and the same size on screen at every zoom (pennant 21 px tall). A note on a face turned
  away from the camera is drawn outlined. With Layers apart, pins and spots sit on their outer sheet.
- States: normal, hovered (the full text in a bubble), selected (blue ring: the note open in a card), imported from a file
  (white with a grey edge).
- Flags whose feet are closer than 28 px merge into one flag with a count. Hover or tap on it fans the notes out in a
  column, so every note is one more action away.
- A flag always wins over a pin, part or line under it, for clicks, taps and hover.
- The old "✎" tags and the notes painted into the 3D board texture go.

## Reading, editing, moving, deleting
- Hover a flag: the full text in a bubble. Click or tap it: the same small card, reading. Click the text to edit it;
  "+ Add line" adds a dated line at the end (the common "new reading" case); Delete. Touch gets 44 px buttons: Edit,
  + Line, Move, Delete.
- Move ("move its attachment with a drag"): press a flag and drag (touch: long-press the flag, then drag). While
  dragging, the flag follows the pointer, the pin or part under it is outlined, and a label says what it will attach to:
  "→ U5 pin 7", "→ U5", "→ board spot". Let go and the same note (id, text, date) is attached there; no retyping. Esc
  while dragging puts it back. A drag that does not start on a flag pans or turns the board as before. On touch, Move
  in the card does the same with a tap on the new place.
- Every delete and move shows a toast with Undo for 8 seconds; Ctrl/Cmd+Z does the same. Undo of a delete brings back
  the note with its id and rev + 1; undo of a move puts back the old attachment.

## One list per project; imported notes by source
- "Overlays" leave the interface. A project (one physical board) has one list of its own notes, "My notes": new notes
  always go there.
- Notes imported from a `.notes.json` file keep their own set inside the project, named after where they came from.
  Layers > Notes has a switch for "My notes" and one per imported set ("From Pete's A4000"); their flags are drawn
  outlined. In the Notes tab an imported set can be moved into my notes or removed.
- The Notes tab is the list: a filter box, sort by date or part, imported sets, and Export my notes / Import notes (also
  under the project menu, next to Save and Open project). Clicking a row brings its flag into view and opens its card.
- Migration, nothing lost: stored notes keep their overlays. The set new notes go to is "My notes" (the overlay this
  browser made, else the one that was active). Every other overlay becomes an imported set, shown and editable as
  before; "Move into my notes" folds one in. Each set may carry `from` (where it came from) and `hidden` (not drawn).
  `.abv` files keep version 1 (both new fields are optional and older viewers ignore them); old files load unchanged.

## 3D buttons move into the Layers menu
Lay flat, the two quarter turns, Flip, Reset, Parts and Layers apart move from the stack floating over the 3D board into
the Layers menu, under "3D view", shown while 3D is on. Nothing floats over the board except the transient card, the
bubble and the toast.

## Phone
- Long-press opens a compact card docked at the bottom of the board, above the keyboard; the board moves so the target
  sits above it.
- A plain tap on a pin still opens the pin card (Follow signal, Add note). Tapping a flag opens its card with 44 px
  buttons; the flag stays visible above it.
- Following a signal from the pin card moves the board so the pin is not hidden under the panel sheet.

## Keyboard and screen readers
`[` and `]` step through the notes in 2D and 3D and open each one's card; the status line announces the note's
attachment and first line. The card's controls are ordinary buttons and a text box with labels.

## Where it lives
- `web/src/notes.ts`: the data (unchanged format; `from`, `hidden`, `move`, `restore`, `adopt`, my-notes choice). Unit tests.
- `web/src/flags.ts`: flag layout, clustering, fan-out and hit testing, pure, unit tests; `flagdraw.ts` draws them.
- `web/src/quick.ts`: target labels and anchors ("Note on U5 pin 6 · _CC_ENA", "→ board spot"), unit tests.
- `web/src/undo.ts`: the undo list, unit tests.
- `web/src/notecard.ts`: the card on the board. `notesui.ts`: the Notes tab and the glue. `main.ts`: gestures, drag.
- `web/src/three3d.ts`: what is under the pointer (pin, part or board point), screen points for anchors, a hook after
  each frame for the flag layer; notes are no longer painted into the face textures.
- Browser checks in `tools/test_viewer.py`, from the audit: pin, part and spot notes in 2D and 3D, desktop and phone,
  in at most 2 actions besides typing, anchor kind checked; the Details panel unchanged after a note while following a
  signal; 3D flag height 16 to 24 px at the default view and zoomed in, and in front of the part body; drag a flag 50 px
  and more onto another pin: attachment changed, text unchanged, view not moved, Undo puts it back (2D and 3D); a tap on
  a flag within 10 px of a pin on the phone opens the note; delete then Undo gives the same id with rev + 1.

## Step 2: status keys (milestone 50)
With the pointer over a pin, part or spot: `1` OK, `2` Bad, `3` Check drops a status flag (the same flag with a status
shape and colour: ✓ OK, ✕ Bad, ? Check); text stays optional and can be typed into the same card. The same key again on
the same target clears the status; another number changes it. Shown in 2D, 3D, the notes list and the pin lists, saved in
projects and `.abv` files (format version 2; version 1 still read). Colours read in every theme and never stand alone
(shape and icon too). Touch: OK / Bad / Check buttons in the quick card. No four-choice ring.

Built 19 December 2026. A status key does not open the card: it drops or changes the flag at once and says so ("U5 pin
6: Bad. N adds text.", with Undo), so a row of pins can be marked as fast as the pointer moves; a digit typed into an
open card would otherwise be lost to the key. `N` on a marked pin opens its card with the status shown as OK / Bad /
Check buttons, which also set it on touch and in a note's card. Over a flag, a key changes that note. Clearing the
status of a note with no text deletes it (Undo brings it back). Colours: OK `#1f8a4c` circle with ✓, Bad `#c62828`
square with ✕, Check `#9a5b00` diamond with ?, a white sign and the theme's halo round it; darker than every signal
colour, which are bright. A notes file stays version 1 (an older viewer reading it drops the status); a project file is
version 2.

## Note colours (20 December 2026)
Owner: "could we just add a color WHITE, RED, GREEN, YELLOW swatch that you could click on in edit mode?" Four swatches in
the card; none chosen keeps the theme's note colour; the chosen one again clears it. Fixed colours with a dark label and a
darker edge, checked for 4.5:1 label contrast and 3:1 against every theme's board. A status keeps its sign in place of the
flag icon. Optional `colour` on a note; file versions unchanged.
