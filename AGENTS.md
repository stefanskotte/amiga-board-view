# Adding a board: procedure for coding agents

Someone has brought you design files for an Amiga board. Follow these steps in order. People cut and bridge traces based on what this site shows, so **never guess a connection, a pin number or a value**: show what is unknown as unknown.

Read `HANDOFF.md` first. It has the data format, the readers and the known issues.

## 1. Identify the files, the revision and the licence

- Format: KiCad (`.kicad_pcb`), Sprint-Layout 6 (`.lay6`) with its Gerbers, or something else. Other formats need a reader first. Ask before writing one.
- Revision: from the files themselves (title block, board name, changelog), not from the file name alone.
- Licence: an open licence (GPL, CC, CC0…) or the author's own written terms that allow sharing.
- **Stop and ask the person** when:
  - the licence is unclear or missing;
  - the files might come from amigapcb.org, beavertail.co.uk or another PCB Explorer site. That data was never released openly and is never used here;
  - the files are scans or measurements of someone else's closed work.

## 2. Write `boards/<id>/board.yaml`

Copy a board of the same kind:
- `boards/a4000/` for KiCad;
- `boards/rea1200-r17/` for Sprint-Layout.

The fields are checked by `tools/manifest.py`:
- `sources`: each with a `url`, its `licence`, and exactly one pin:
  - `commit` (the full 40-character id) for a git repository;
  - `sha256` for a zip file. Compute it with `shasum -a 256 file.zip`. Zips inside the zip are unpacked into a folder of the same name.
- `layout`:
  - `reader: kicad` with `path`;
  - or `reader: sprint` with `path` (the `.lay6`) and `gerbers` (`top`, `bottom`, and `inner1`, `inner2` on a four-layer board). Add `board` when the file holds several boards.
- `kind` and `note`: what the board is, and how it differs from the original, in the author's words where they wrote any. Quote terms exactly.
- `power_nets`: only names the source itself uses. A Sprint board has generated names, so leave this out: its inner-plane nets are left out of the star view instead.
- `schematic`: a set from `schematics.yaml`. Use `same_revision: false` and a `note` unless it is exactly the board's revision.
- `known_track_mismatches`: start at 0. See step 3.

Never put email addresses or private paths in any file. `tools/check_public.py` checks for them.

## 3. Convert and read every report

```
.venv/bin/python tools/fetch_sources.py
.venv/bin/python tools/convert.py
```

- `convert.py` prints, for each board, the track ends that land in a pad of another net.
  - For each mismatch, find out why: open the design file, a schematic, or the board's Gerbers.
  - Write each one up as a known issue in `HANDOFF.md`, and set `known_track_mismatches` to the count.
  - **Never change the data to make a mismatch go away.**
- A Sprint board stops the build when:
  - its Gerbers don't line up with the layout;
  - a pad has no copper under it;
  - a track in the layout joins pads that the Gerbers leave apart.

  Each of these means the files are not the same revision. Find the matching files; don't weaken the check.

## 4. Link schematics and pinouts

- Schematic: `schematic` in `board.yaml`. If the board renumbered parts, add a mapping table. References that don't map are simply not linked.
- Port pinouts: `boards/<id>/pinouts.yaml` (see `boards/a4000/pinouts.yaml`). Only boards with real pin numbers can have them. A Sprint board's pads are numbered in file order, not by pin.
- `.venv/bin/python tools/export_data.py` compares every port pin with the board's nets. Explain each difference in `known`, with the reason.

## 5. Try the repair agent on it

The Agent tab and `https://amigainfo.com/mcp` answer from the board data, so the new board is in both once `tools/build.py` has run. Nothing needs registering. Two things do need you:

```
.venv/bin/python tools/build.py
node web/eval/run.mjs --ready <id>
node web/eval/run.mjs --volts <id>
node web/eval/run.mjs --board <id> --record
```

- `--ready` lists what the agent has to go on and what it lacks: chips without a name, connectors without pin functions, chips without pin roles, unnamed signals, disputed pins. Fill in what a source gives (`part_names.yaml`, `pinouts.yaml`, `net_names.yaml`, `values.yaml`; `passives.yaml` is made by `tools/sheet_passives.py` for a board without values whose schematic is a drawing with text: add the board to its `BOARDS` and run it) and leave the rest unknown. Where the reader cannot follow a chip's lines on the sheet, read them yourself and put them in its `values.yaml` entry as `pins:`; the build compares them with the board (`tools/part_values.py`). Put what stays missing in the pull request.
- `--volts` lists the voltage expected on every signal that has one, and why (`web/src/volts.ts`). It needs nothing from you, but read it through: a voltage that cannot be right (12 V on an audio output) points at a wrong value or connection in the source. Settle that first. If you can't, name the signals in `board.yaml` as `no_volts:` with the reason, and they show none. A supply that gets none usually lacks a part value.
- Pin roles (input, output, which input makes which output) come from `chips/*.yaml` by themselves for a part whose value names a chip there and whose supplies and pin order fit it. `chips_whose_pins_do_not_fit` says why one was refused: often a wrong value or a fault in the board data, so look at it, and never force a match. To add a chip, put its pins in `chips/custom.yaml` with the source of each direction, and its value in `chips/_match.yaml`; a direction no source gives is `unknown`. A programmed chip (PAL, GAL) is known by its place, not its value: compare its pins with the board's nets first, then add the place to `WANT` in `tools/fetch_pals.py`. `tests/test_chips.py` checks them on every board.
- `--board` asks a real model repair questions about the board and marks the answers against its netlist. The questions are made from the netlist, so you need not write any. It uses Claude Code and its sign-in; `--via openrouter --model <model>` uses `OPENROUTER_API_KEY` from the environment instead. It costs tokens, so CI never runs it.
- Read the answers it saves in `build/eval/`. When one is marked wrong, find out why: the board data, the lookups (`web/mcp/`), the instructions (`INSTRUCTIONS` in `web/mcp/tools.ts`) or the marking (`web/eval/grade.ts`). **Never loosen a check to make a wrong answer pass.**
- `--record` notes the result in `web/eval/tried.json`. `tests/test_agent.py` fails until every board is there without a fault.
- If you know a fault this board is known for, add it to `web/eval/cases.json` with the parts the netlist shows on its way.
- If you can't run a model, say so in the pull request, and a maintainer will.

Run `--board <id> --record` again after changing a board's connections or names, and `node web/eval/run.mjs` after changing the instructions or the lookups.

## 6. Check and open a pull request

```
.venv/bin/python tools/build.py
.venv/bin/pytest tests && npm --prefix web test
.venv/bin/python tools/test_viewer.py
.venv/bin/python tools/check_public.py
```

- Add the board's pad count to `EXPECT` in `tools/test_viewer.py`.
- Add the board to the lists in `tests/test_build.py`, `tests/test_export.py` and `tests/test_manifest.py`.
- Update `tests/golden.json` (the sha256 of `build/boards.json`) on purpose, and say why in the commit.

Open a pull request whose description has:
- the converter's output for the board;
- the mismatches and what each one is;
- the licence and where it is written;
- what `--ready` says the agent lacks on this board.
