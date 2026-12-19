# Project files: one project per physical board

Stefan, 17 December 2026: "a project per physical board, several at once". 19 December 2026: "The shares of project
files should just be a single file with abv file extension that contains a saved state". Design approved by the owner
on 19 December 2026.

## Intent
A repairer works on real boards, often several of the same design at once ("Peter's A1200, no video" and "my A1200").
Each needs its own notes, its own build ticks and its own place on the board, and the whole lot should go to someone
else, or to another computer, as one file.

## What a project is
- One physical board: a name the user chooses and the board design (board id) it is.
- It holds its own notes and overlays, its build-mode ticks, its followed signals (the pills, with the "through series
  parts" setting and its depth) and its last view (2D or 3D, side, zoom, position, repair or build).
- Several projects at once, also of the same design.

## Switching
- A project picker beside the board picker in the slim top bar (nothing floats over the board). It lists every
  project, grouped by board. Choosing one opens its board where it was left.
- New, rename and delete project. Delete asks first. Compact on phones (inside the phone menu like the rest).

## Migration
- Notes and build ticks already in this browser become that board's default project, named after the board. Its
  storage keys stay the ones used today (`abv-notes:<board>`, `abv-build:<board>`), so nothing moves and nothing can be
  lost; other projects use `abv-notes:<board>@<project>` and `abv-build:<board>@<project>`.
- Note export/import (`.notes.json`) and build progress export/import work as before, inside the current project.
- Links (`#board=...`) never carry project contents. A link opens its board in that board's last-used project.

## Save and open
- "Save project" writes one file named after the project (`Peters-A1200.abv`), JSON inside:
  `{"format": "amiga-board-view-project", "version": 1, "name", "board", "saved", "notes", "build", "followed", "view"}`.
  Downloaded through a blob link, so it works from file://.
- "Open project", or dropping an `.abv` file on the page, opens it as a new project. It never merges into or overwrites
  an existing one; a name already in use gets " (2)", then " (3)" and so on.
- Unknown top-level keys are kept with the project and written back on the next save, so later versions can add the
  repair log or readings without older pages dropping them.

## Safety
- An opened file is data only: `JSON.parse`, never eval or HTML; all text is rendered as text.
- Limits: 5 MB per file, at most 50 overlays, 5000 notes an overlay, 20000 build ticks, 8 followed signals, names
  of 80 characters.
- Checked against the board: a note on a part or pin that is not on this board is kept and marked "not on this
  board", never dropped. Followed signals not on the board are named as not found, as links are today.
- A file for a board id we don't have is refused with a clear message. Bad JSON, the wrong format or a newer version
  gives a clear message and nothing changes.

## Out of scope now
Merging two projects, readings per net, the repair log (the format leaves room for them).

## Where it lives
- `web/src/project.ts`: the file format (write, read and check), names and file names, and the project list in
  localStorage (`abv-projects`), with migration. Pure, tested with vitest.
- `web/src/notes.ts` and `web/src/progress.ts` take a project scope for their storage key.
- `web/src/main.ts`: the picker, the menu actions, drop, and saving the project's state as the user works.
- Browser checks in `tools/test_viewer.py`.
