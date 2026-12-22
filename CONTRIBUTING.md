# Contributing

Thank you for helping. Amiga Board View is used at the bench: people cut and bridge traces based on what it shows. So the one rule is **never guess a connection**. What the sources don't say is shown as unknown.

## Report an error

Open an issue that says:
- the board;
- the part, pin or signal;
- what the site shows;
- what you measured or read, and where (schematic sheet, photo, meter).

A link from the site (Copy link) takes others straight to it.

## Add a board

Boards come from openly licensed design files, or from the author's own written terms that allow sharing.
- Please don't send data from amigapcb.org, beavertail.co.uk or other PCB Explorer sites: it was never released openly.
- If you're not sure about a licence, open an issue first and ask.

The steps are the same for people and for coding agents. They are written out in [`AGENTS.md`](AGENTS.md). In short:

1. Find the design files, their revision and their licence.
2. Write `boards/<id>/board.yaml`, with each source pinned to an exact git commit or zip checksum.
3. Run the converter and read its report. Explain each mismatch it finds; don't change the data to hide one.
4. Link the board's schematic and its port pinouts where they exist.
5. Try the repair agent on the board: one command asks it questions made from the board's netlist and marks the answers.
6. Run the checks and open a pull request with their results.

Every pull request is converted and checked automatically. Branches of this repo also get a preview link.

### Readers

- **KiCad** (`.kicad_pcb`): nets are named in the file.
- **Sprint-Layout 6** (`.lay6`) with the board's Gerbers:
  - the `.lay6` gives the parts;
  - the Gerbers give the copper. Connections are copper that touches, so nets get generated names like `Net-(U8-Pad1)`;
  - Sprint files have no pin numbers, so pads are numbered in file order;
  - these boards carry a banner: a missing line is not proof that there is no connection.

Other formats need a reader. Open an issue first.

## Change the viewer

The viewer is the TypeScript app in `web/`. Edit `web/`, never `dist/`. Before a pull request:

```
npm --prefix web test
.venv/bin/pytest tests
.venv/bin/python tools/test_viewer.py
.venv/bin/python tools/check_public.py
```

## Licence

Code is GPL-3.0-or-later. Board data keeps the licence of its source, shown on every board. By contributing you agree that your code is released under GPL-3.0-or-later, and that board data you add may be shared under its source's licence.
