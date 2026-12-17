# Flight over the board (an Easter egg)

Stefan, 17 December 2026: "Steer it along, like a free world adventure over the board shown, you die if you hit a
component"; "hide it like a small spacecraft as an Easter egg somewhere". It brings together two backlog items, riding
along a trace in 3D and the trench run.

## What it is
- In the 3D view a tiny spacecraft (about 3 mm) is parked on the top side, on the board's emptiest corner. Nothing
  points to it. A click on it takes off; Esc lands it back at its spot.
- You fly it freely, low over the board. The camera follows just behind and above.
- Steering: arrow keys or WASD turn left/right and climb/dive; Shift goes faster, Space brakes. On touch: drag.
- Crashing into a part's body (its box, its package shape's box or its 3D model's box, at its height), into the
  board, or flying off its edge ends the run: a short flash, "Crashed into U150 (FAT GARY)" in the status, and the
  ship is back at its spot after a moment. Over a part is fine: climb to clear it.
- Followed signals glow on the board as always, so a trace can be chased across it.
- The top bar's status shows the part below the ship and the distance flown; nothing floats over the board.
- Sound: an engine hum and a crash, both made with the Web Audio API in the page, nothing recorded. The ship is our
  own shape. Nothing is taken from any film or game.
- Works in the offline file. Leaving 3D, switching board or Esc ends a flight.

## Not now
Scores, enemies, flying under parts, several players.

## Approaches
- A physics engine (cannon.js and the like): heavier, a dependency, nothing a box test cannot do. Dropped.
- Riding locked to a trace: not the "free world" asked for. Dropped.
- Chosen: simple steering in `web/src/flight.ts` (pure, tested: the step, the hit test against part boxes, the
  parking spot) and the ship, camera, keys and sound in `web/src/three3d.ts`.

## Left to the builder
Exact speeds, the ship's look, the parking corner rule.
