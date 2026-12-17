# Start page, help, and a Details pane in the layout

Approved by Stefan on 17 December 2026 ("the start page is spot on"; the pane: "fit into the view, rather than overlapping the schematics, then make it possible to resize the width as the schematic window allows").

## Why
The site jumped straight into the first board in the list. A newcomer met a dense board and many controls with no word on what the modes do. People on wide monitors also want the details beside the board and schematic, not over them.

## Start page
- Shown at the bare address (no `board=` or `schematic=` in the link), in the site and the offline file. Shared links open their board directly. The title in the top bar goes back to it; the browser's Back button does too.
- Top to bottom: one line on what this is; "Continue with <last board>" for a returning visitor; the boards as cards grouped by machine (A500, A600, A1200, A2000, A3000, A4000, A4000T, CD32, cards), each with its name, what it is (Commodore original, remake, clone) and badges for schematic and port pinouts; "How it works"; source, licences, offline download and reporting at the foot.
- How it works: Repair mode, Build mode, 2D / 3D and sides, Schematic, Notes, what "no known connection" and "no value listed" mean, keys. Plain text on the page, no tour.
- The About box keeps credits and links, and points to the help.

## Details pane
- From 1100 px wide the pane is a column of the layout to the right of the board and schematic, with a drag handle (and arrow keys) like the schematic's. Its width is kept in this browser.
- Narrower screens keep today's slide-over panel and bottom sheet.

## Calls made (Claude)
- A returning visitor still sees the start page, with Continue on top, rather than skipping it.
- Machine groups come from the board names; the badge from the board's own `kind` line.
