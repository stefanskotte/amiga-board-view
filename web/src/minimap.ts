import type { Box } from './model'
import type { Viewport } from './view'

/** The minimap's maths: a small picture of the whole board in the panel, with the part on screen as a rectangle.
 *  Pure, no DOM (the drawing is minimapui.ts). Board units are 0.01 mm, minimap units CSS pixels. */

/** How the board sits in the minimap: scale s, the board point (bx, by) drawn at (x0, y0). The bottom side runs right
 *  to left, as in the board view. */
export interface MiniFit { s: number; x0: number; y0: number; bx: number; by: number; sx: 1 | -1 }

/** Fit the board's box inside a w x h minimap with pad pixels round it, keeping its shape, centred. */
export function miniFit(box: Box, w: number, h: number, side: 0 | 1, pad = 4): MiniFit {
  const bw = box[2] - box[0] || 1, bh = box[3] - box[1] || 1
  const s = Math.max(1e-9, Math.min((w - 2 * pad) / bw, (h - 2 * pad) / bh))
  const sx = side ? -1 : 1
  return { s, sx, x0: w / 2 - sx * bw * s / 2, y0: h / 2 - bh * s / 2, bx: box[0], by: box[1] }
}
export const toMini = (f: MiniFit, x: number, y: number): [number, number] => [f.x0 + f.sx * (x - f.bx) * f.s, f.y0 + (y - f.by) * f.s]
export const fromMini = (f: MiniFit, X: number, Y: number): [number, number] => [f.bx + (X - f.x0) / (f.sx * f.s), f.by + (Y - f.y0) / f.s]

/** The part of the board on screen, in board units, sorted: the board view's top left w x h pixels (w, h: what the
 *  open panel leaves free of the board). */
export function seenBox(v: Viewport, w: number, h: number): Box {
  const a = v.toBoard(0, 0), b = v.toBoard(w, h)
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])]
}
/** How much of the board's box is on screen, 0 to 1. */
export function seenShare(seen: Box, box: Box): number {
  const w = Math.min(seen[2], box[2]) - Math.max(seen[0], box[0]), h = Math.min(seen[3], box[3]) - Math.max(seen[1], box[1])
  const all = (box[2] - box[0]) * (box[3] - box[1])
  return w > 0 && h > 0 && all > 0 ? w * h / all : 0
}
/** The view rectangle in minimap pixels: x, y, w, h, at least min pixels each way (kept centred), so it stays visible
 *  when zoomed far in. */
export function miniRect(f: MiniFit, seen: Box, min = 0): [number, number, number, number] {
  const a = toMini(f, seen[0], seen[1]), b = toMini(f, seen[2], seen[3])
  let x = Math.min(a[0], b[0]), y = Math.min(a[1], b[1]), w = Math.abs(b[0] - a[0]), h = Math.abs(b[1] - a[1])
  if (w < min) { x -= (min - w) / 2; w = min }
  if (h < min) { y -= (min - h) / 2; h = min }
  return [x, y, w, h]
}

/** Move the view, at the same zoom, so board point (x, y) is in the middle of the free w x h of the board view.
 *  With box, a point beside the board is taken to the nearest point on it. */
export function centreOn(v: Viewport, x: number, y: number, w: number, h: number, box?: Box) {
  if (box) { x = Math.max(box[0], Math.min(box[2], x)); y = Math.max(box[1], Math.min(box[3], y)) }
  const [X, Y] = v.toScreen(x, y)
  v.ox += w / 2 - X; v.oy += h / 2 - Y
}

/** Shown once less than SHOW of the board is on screen; hidden again only above HIDE, so it does not flicker on and
 *  off (and move the panel's contents) while zooming about the threshold. */
export const SHOW = 0.8, HIDE = 0.95
export const wantMinimap = (share: number, shown: boolean) => shown ? share < HIDE : share < SHOW

/** The user's choice, kept as abv-minimap ('1' or '0'); with none, on except on a phone, where the panel is a sheet
 *  over the lower half of the board and has no room for it. */
export const minimapDefault = (kept: string | null, phone: boolean) => kept === '1' ? true : kept === '0' ? false : !phone
