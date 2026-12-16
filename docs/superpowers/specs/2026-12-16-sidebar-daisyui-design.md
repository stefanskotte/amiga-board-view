# Sidebar and daisyUI: design

Approved by Stefan on 16 December 2026:
- "go ahead with the sidebar and daisyUI next";
- "icon rail is fine, go ahead with the sidebar".

## Why
The top bar takes height from the board, and it grows taller as more boards and controls arrive. Stefan's backlog asks for "the top menu as a sidebar that can be toggled, to leave room for the board" and to "rebase the UI on daisyUI".

## Approaches
- **A. Convert step by step, keeping every element id (chosen).**
  - First move the top bar into a left sidebar using the existing CSS.
  - Then add Tailwind 4 and daisyUI 5, and convert the controls to daisyUI components.
  - The browser tests (`tools/test_viewer.py`) guard behaviour at each step, because the ids they use stay the same.
- **B. Rewrite all the markup in daisyUI at once.** Faster to write, but it breaks most browser tests at the same time, so a broken behaviour could slip through.
- **C. daisyUI's `drawer` component for the layout.** Its checkbox-driven layout clashes with the board / schematic / panel grid and the schematic split. Instead, the sidebar is a grid column that the app controls, styled with daisyUI parts (`menu`, `btn`, `toggle`, `select`). (Builder's call.)

## Design
- **Desktop.**
  - The header becomes `nav#side`, the first grid column at full height.
  - It holds:
    - the title;
    - the board picker and the board's kind;
    - Top/Bottom;
    - the layer switches;
    - Schematic;
    - Clear signals;
    - Copy link;
    - About.
  - The board column gets the full height.
- **Icon rail.**
  - A ≡ button collapses the sidebar to a narrow rail of icons with tooltips (labels as `title` and `aria-label`).
  - A rail item that needs room opens the sidebar: the board picker and the layer switches.
  - The browser remembers the open or collapsed state in localStorage (`abv-sidebar`). It starts open on wide screens.
- **Phones (760 px or narrower).**
  - The sidebar is hidden.
  - A ≡ button at the board's top left opens it over the board, with a backdrop.
  - Escape, the backdrop, or choosing a board closes it.
- **Copper-only banner.** A slim strip across the top of the board, always visible when the board has one.
- **Right panel.** Unchanged in place: search, part or signal, notes, and Source and licence (collapsed by default).
- **daisyUI.**
  - Tailwind 4 through `@tailwindcss/vite`, without Preflight, so the existing styles are not reset under us.
  - daisyUI 5, with one custom dark theme `abv` in today's colours: background #14171c, panel #1c2027, accent #f0b35a.
  - The compiled CSS is inlined in the single HTML file. No CDN, still works from `file://`.
  - Converted controls:
    - buttons → `btn`;
    - segmented groups → `join`;
    - selects → `select`;
    - checkboxes → `toggle` or `checkbox`;
    - the About dialog → `modal`;
    - chips → `badge`;
    - toast and cards keep their own look.
- **Accessibility.** The rail's buttons carry the same accessible names as today's buttons. The sidebar is a `nav` with `aria-label="Board controls"`, and the ≡ button has `aria-expanded`.

## Not in scope
Any new feature. The look changes, the behaviour doesn't. Every existing browser test must still pass, except the top-bar height checks, which become sidebar checks.
