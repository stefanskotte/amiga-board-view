# Schematic reader: settle disputed pins from the schematics

18 December 2026. Owner's request: "can we traverse schematics and fix these problems ourselves?" and "yes, write up the schematic reader design".

## Why

Chris's boards (amigapcb.org data) carry pins where the netlist and the traced copper disagree (`disputed` in the board data). The A4000T Rev 4 alone has 315. The viewer shows them as unknown and, since PR #33, says where the copper goes. Repairers in the #reamiga channel ran into the same faults in other viewers built on this data (16 December 2026: U156 on the A4000T, where the copper joins pins 8, 9 and ground to _STERM).

The AmigaWiki schematics we already ship are redrawn vector PDFs, not scans. Their text has pin numbers, signal labels, part references and "NC" marks. Their wires are separate stroked paths (about 500 on the A4000T's U156 page). A connection list read from them can tell, pin by pin, which of the two claims the design supports.

Success: most disputed pins on Chris's boards get a schematic answer, each one traceable to a sheet and a spot on it. The reader's error rate is measured, not assumed. No pin is named on a guess.

## Goals

- Read each AmigaWiki schematic PDF into a connection list: per part and pin, the signal it is drawn on.
- For each disputed pin on a board with a matching schematic, record what the schematic says.
- In the viewer, show the schematic's answer beside the netlist's and the copper's, with a link to the spot on the sheet. When the schematic agrees with one side, the pin is labelled with that net, marked "from the schematic".
- Measure the reader on boards whose real netlist we have, and publish the measured agreement in the board's notes.

## Non-goals

- Replacing Chris's netlist or copper wholesale. The reader is used where the data contradicts itself, and as a cross-check report. It does not rewrite pins the data agrees on.
- Reading scanned schematics (the Commodore service manual PDFs). Scans would need OCR and line tracing, a different and much less reliable job.
- Settling pins that have no schematic, or boards whose schematic is for another revision without a check (see Constraints).

## Anti-goals

- A pin named from a misread schematic. People cut and bridge traces based on this. One wrong "settled" pin does more harm than a hundred honest unknowns.
- A schematic answer with no way to see where it came from.

## Constraints

- CLAUDE.md: never guess a connection; every board shows its source and how it differs. Schematics are an allowed source.
- Licence: the AmigaWiki PDFs are CC BY-NC-ND 3.0, shown unchanged with credit (decided 15 December 2026). The reader extracts facts (which pin is on which signal), which is not a derivative drawing. The PDFs themselves stay unchanged. Credit the schematic on every pin it settles.
- Revisions: each `board.yaml` says whether its schematic is for the same revision (`same_revision`). Only two pairs are:

  | Board | Schematic | Disputed pins |
  |---|---|---|
  | A4000T Rev 4 | `A4000T_R4` | 315 |
  | CD32 Rev 3 | `CD32_R3` | 101 |

  The rest are different revisions, and no list of revision differences exists in the repo:

  | Board | Schematic | Disputed pins |
  |---|---|---|
  | A1200 Rev 1D.1 | `A1200_R1` | 98 |
  | A1200 Rev 2B | `A1200_R2` | 40 |
  | A4000D Rev 2 | `A4000_Rb` | 147 |
  | A600 Rev 2A | `A600_R2` | 629 |
  | CD32 Rev 4.1 | `CD32_R4` | 101 |
  | A500 Rev 8A | `A500_R6` | 455 |
- Offline: the output is data in `boards.json`, so it works from `file://`.

## Approaches

1. **Vector reading (recommended).** Read each page's text with boxes (as `tools/schematics.py` already does with Poppler) and its stroked paths (`pdftocairo -svg`, or PyMuPDF's drawings). Then:
   - snap wire ends together;
   - attach pin numbers to the pin stubs of each part symbol;
   - join wires that touch or meet at a junction dot;
   - name each joined group by its label, power symbol or off-sheet connector.

   Cost: a few days, plus tuning per drawing style. All the AmigaWiki sheets share one redraw style, which helps.
2. **Text only.** Use the pin number and label words near each part, with no wires. This is cheap, and it catches "NC" and labels placed right at a pin. It misses anything joined by a wire run, which is most of a schematic. Too little to settle much.
3. **Rasterise and trace.** Render the pages and trace lines in the image. It works on scans too, but it is slower, and it misreads crossings and junctions. The vector data is already there, so there's no reason to throw it away.

Recommended: 1, with 2's "NC" and the at-pin labels as an extra check.

## How it works (approach 1)

- `tools/schread.py`, per PDF page:
  - **words** with boxes;
  - **segments** from stroked paths, grouped by stroke colour and width so that wires, symbol bodies, the frame and the title block can be told apart (learned per drawing style);
  - **junction dots** (small filled circles).
- **Parts:** each reference word (U156, R67) is tied to the symbol body nearest it. Its pins are the short segments that leave the body, each with the number word beside it. Multi-unit parts (one 74F00 drawn as four gates, each labelled U156, plus a power unit) are merged by reference.
- **Nets:** wire segments are joined where an end meets another segment's end, or meets its middle at a junction dot. Crossings without a dot stay apart. A group is named by:
  - a label word on it;
  - a power or ground symbol;
  - an off-sheet arrow or port with a name, which joins same-named groups across sheets.

  A pin stub that touches a group joins that net. "NC" at a pin means not connected.
- **Output, per schematic:** `{ref: {pin: net | 'NC'}}`, with each pin's page and box for the link. It is cached in `build/sch/` like the word index.
- **Comparing with the board:** names are compared after normalising (`_`, `~`, a trailing `*`, case), as port pinouts do. Each disputed pin gets a sixth element `[sheet net, page, x, y]`, where the net is the board's net index or -1 for a name the board doesn't have, or `null` where the schematic is silent or ambiguous.
- **Viewer:** the dispute text adds what the schematic says and links to the spot. A pin the schematic settles is labelled with that net and "from the schematic (page n)", so it can be followed like any other.

## Measuring before trusting

- **Answer key:** boards with an AmigaWiki schematic and an open netlist with real pin numbers and signal names.
  - The rhaamo A2000 against `A2000_R6`.
  - The Acill A4000 replica against `A4000_Rb`. Its pad data descends from scratje's work, which came from amigapcb.org, so it is not fully independent of Chris's data. It is used as a check of the reader, not of Chris's data.
  - The ReAmiga boards (ReA1200, ReA3000, ReA4000CR, ReCD32) are not usable yet. Their pads are numbered in file order and their nets have generated names, so neither pin numbers nor names can be compared. A weaker test would be possible later: do pins the schematic puts on one net also share a net on the board? It needs a pad-to-pin map first, which is not done.
- **Per board:** the share of pins the reader names, and of those, the share that match the netlist.
- **Mismatches:** each goes in a report file, and is sorted by hand into "reader error" or "the board differs from the sheet". The second kind must cite something: a remake's own notes, or the copper. Only reader errors count against the bar.
- **The bar:** the reader settles pins only when its agreement on both answer-key boards is at least 99.5% (proposed). The measured figure goes in the board's notes. Below it, the viewer shows only "the schematic suggests …" with the link.
- **Spot check:** before shipping, check 20 settled A4000T pins by eye on the sheet, including U156.8, U156.9 and P652.21.

## What a schematic answer settles

Chris's netlist uses the same signal names as the AmigaWiki sheets and may have been typed up from them. If so, the schematic will mostly side with the netlist, and that is not an independent check. The copper is what the physical board has, and it can differ from the design for real reasons: rework, untraced inner planes, or a tracing error. The rule is the owner's to choose (see Open questions):

- (a) The schematic and the netlist agreeing is enough: the pin takes the net, marked "from the schematic".
- (b) The pin shows "designed on X (schematic and netlist), but the copper here goes elsewhere". The net is not used for following signals.
- (c) A pin is settled only when the schematic agrees with the copper. A pin where the schematic agrees with the netlist stays at (b).

Decided (owner, 18 December 2026: "go with c"): (c) to settle, with (b)'s wording for the rest. Where the copper is likely the error (U156's oversized pad), (b) still tells the repairer what the design intends, without claiming the board matches it.

## Decided

- Approach 1, vector reading.
- A pin is settled only where the schematic agrees with the copper (rule (c)). Where it agrees with the netlist instead, the pin shows "designed on X, but the copper here goes elsewhere" and stays without a net.
- The bar is measured on two boards, the A2000 and the A4000 replica, with mismatches sorted by hand (owner: "two boards is fine").
- Disputed pins only. Agreeing pins are not rewritten.
- First boards: the two same-revision pairs, A4000T Rev 4 and CD32 Rev 3 (416 disputed pins). The other revisions get "the schematic suggests …" at most, until a list of revision differences exists.
- Settled pins are marked "from the schematic" with a link to the spot.

## Left to the builder

- PyMuPDF versus `pdftocairo -svg` for the paths: either is fine, but Poppler is already a dependency.
- How to recognise symbol bodies, pin stubs and power symbols in this drawing style.
- The cache format, and the shape of the mismatch report.

## Open questions for the owner

Answered 18 December 2026: rule (c), and two answer-key boards. Still open, with the proposal used until answered:

1. Other revisions (the A500 Rev 8A against Rev 6, the A600, the A1200s): "suggests" only, as proposed, or is there a source of revision differences to use?
