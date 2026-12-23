# Amiga Board View

Open Amiga motherboard explorer for repairers and makers of new boards: free to use, copy and host. Read `HANDOFF.md` before changing anything: it has the history, data format, known issues and next steps.

## Commands
```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # once
npm --prefix web ci                    # once; Node 24
.venv/bin/python tools/fetch_sources.py # fetch pinned board sources (skips ones present)
.venv/bin/python tools/convert.py      # sources/ -> build/boards.json, checks tracks against nets
.venv/bin/python tools/build.py        # -> dist/: index.html + data/ (site), Amiga-Board-View.html (offline)
npm --prefix web test                  # viewer unit tests
.venv/bin/python tools/test_viewer.py  # offline file from file://; --serve for the site. Needs Google Chrome
.venv/bin/python tools/test_refresh.py # a refresh brings everything back; --serve for the site
.venv/bin/python tools/test_chat.py    # the Agent tab's chat, with a stand-in for the model providers
node web/eval/run.mjs                  # repair questions to a real model, marked against the netlist; by hand, costs tokens
```
The viewer is the TypeScript app in `web/`. Edit `web/`, never `dist/`. Each board is `boards/<id>/board.yaml`; what chips' pins do is `chips/`; adding one is `AGENTS.md`, including trying the repair agent on it. Before committing: `.venv/bin/python tools/check_public.py` and `.venv/bin/pytest tests`.

## Constraints
- Board data comes from openly licensed projects, schematics, scans or measurements. One exception: Chris's own amigapcb.org data, which Stefan holds and published under CC BY-SA 4.0 at github.com/stefanskotte/amigapcb-data (16 December 2026), credited to Chris. Nothing comes from beavertail.co.uk or other PCB Explorer clones, and never publish their app code, mirroring tools or request files (reasons in `HANDOFF.md`).
- The output stays one HTML file that works from `file://` with no network.
- Every board shows its source, licence and how it differs from the original.
- Never guess a connection. People cut and bridge traces based on this; show unknowns as unknown.
