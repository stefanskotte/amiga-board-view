# Start page on one screen

Owner, 18 December 2026: "redo the start page, so you can contain all of it in one, have a ux agent review it for improvements". Owner picked approach A ("A definitely").

## Why

The start page is where every visit begins, and today it is almost four screens tall (3,127 px in an 854 px window at 1440×900). The 29 boards sit in big cards, the ten A1200 cards repeat the same sentence, and seven help articles follow. A repairer has to scroll to find their board.

## Goal

At a common laptop size (1280×720 and up) everything on the start page shows at once, with no scrolling: what this is, Continue with the last board, every board by machine, and the ways out (help, offline file, problems, About). On a phone it may still scroll, but much less.

Non-goals: changing what a board says about itself, the board list in the top bar, or any view past the start page.

## Approaches

- **A, chosen:** boards fill the page, one compact line of links per machine. "How it works" moves into its own dialog, opened from More, from the start page and with `?`. One footer line holds the links.
- B: split screen with help as tabs on the right third. Rejected: it takes a third of the width from the boards.
- C: help as seven headings that open in place. Rejected: opening one brings scrolling back.

## Design

- **Header:** the title, one line of lede, and Continue with the last board on the same row where there is room.
- **Boards:** one row per machine, in today's order (A500 … CD32, Expansions). The machine's name sits in a narrow left column. Its boards follow as compact links that wrap, Commodore originals first, as today. Each link shows the board's name and a small tag (Original, Remake, Clone, Open design). Small marks show Schematic and Port pinouts.
- **A board's longer description** ("Open remake of the Commodore A1200 Rev 1D.4…") goes into the link's tooltip and stays in the board's own Source panel. *My call:* it is the same text the Source panel already shows, so nothing is lost.
- **How it works:** the seven articles move unchanged into a dialog styled like About. It opens from:
  - a "How it works" item under More;
  - the start page's footer;
  - the `?` key;
  - About's link, which today points to the start page.
  *My call:* the `?` key.
- **Footer:** one line with How it works · Download the offline file (on the website only) · Report a problem on GitHub · About · the code link.
- **Checks:**
  - At 1280×720, the start page does not scroll.
  - Every board is still a link.
  - The help dialog holds the mode and label texts.
  - The offline link shows on the website only.
  - Continue still works.
- **UX review:** once it is built, a fresh UX agent reviews screenshots at desktop, laptop and phone sizes in both themes. Its improvements are made before the PR.

## Left to the builder

The exact sizes, the tag colours within the theme, and the wording of the one-line lede.
