/** The dash pattern for a signal's track on the far side, in board units, for a line `width` wide at `px` units per
 *  screen pixel. Lines have round caps, which add half the width at each end of every dash, so the gap is widened by
 *  the line's own width: the dots stay apart however far you zoom in (a repairer saw them run together). */
export function farDash(width: number, px: number): [number, number] {
  return [Math.max(6 * px, width), width + Math.max(5 * px, 0.5 * width)]
}
