import type { BoardData, Body } from './types'
import type { Viewport } from './view'

/** Closed rings from the board's edge drawing (separate lines and arcs, in any direction), largest first.
 *  Ends closer than `tol` (0.01 mm) are joined. Edges that never close are left out: the caller falls back to the bounding box. */
export function loops(outline: number[][], tol = 5): number[][] {
  const near = (a: number, b: number, c: number, d: number) => Math.abs(a - c) <= tol && Math.abs(b - d) <= tol
  const open = outline.filter(a => a.length >= 4).map(a => a.slice())
  const rings: number[][] = []
  while (open.length) {
    let r = open.pop()!
    for (;;) {
      const n = r.length
      if (n >= 6 && near(r[0], r[1], r[n - 2], r[n - 1])) { r[n - 2] = r[0]; r[n - 1] = r[1]; rings.push(r); break }
      const i = open.findIndex(o => near(o[0], o[1], r[n - 2], r[n - 1]) || near(o[o.length - 2], o[o.length - 1], r[n - 2], r[n - 1]))
      if (i < 0) break
      let o = open.splice(i, 1)[0]
      if (!near(o[0], o[1], r[n - 2], r[n - 1])) o = reverse(o)
      r = r.concat(o.slice(2))
    }
  }
  return rings.sort((a, b) => area(b) - area(a))
}
function reverse(a: number[]) { const r: number[] = []; for (let i = a.length - 2; i >= 0; i -= 2) r.push(a[i], a[i + 1]); return r }
export function area(r: number[]) { let s = 0; for (let i = 0; i < r.length - 2; i += 2) s += r[i] * r[i + 3] - r[i + 2] * r[i + 1]; return Math.abs(s / 2) }

export interface Box3 { cx: number; cy: number; w: number; l: number; a: number; h: number; cls: string }
/** A part's box: centre, width along c0→c1, length along c1→c2, angle of c0→c1 (radians, board coordinates), height. */
export function boxOf(b: Body | undefined): Box3 | null {
  if (!b || !(b[6] > 0)) return null
  const [x0, y0, x1, y1, x2, y2, h, cls] = b
  return { cx: (x0 + x2) / 2, cy: (y0 + y2) / 2, w: Math.hypot(x1 - x0, y1 - y0), l: Math.hypot(x2 - x1, y2 - y1), a: Math.atan2(y1 - y0, x1 - x0), h, cls }
}

/** Texture coordinates of a board point on a face texture drawn by paint() through `v` (v counts from the bottom). */
export function faceUV(v: Viewport, x: number, y: number): [number, number] {
  const [X, Y] = v.toScreen(x, y)
  return [X / v.W, 1 - Y / v.H]
}

/** The board's copper layers from top to bottom: top, inner 1 and inner 2 when they carry tracks or copper areas, bottom. */
export function copperLayers(d: BoardData): number[] {
  const has = (L: number) => d.tracks.some(t => (t[1 + L] as number[]).length > 0) || d.polys.some(p => p[0] === L)
  return [0, ...[2, 3].filter(has), 1]
}
/** Heights (board units, up negative) of n copper sheets pulled apart by `spread` (0..1): together they are the board's
 *  thickness T; fully apart the sheets are 15 mm from each other. */
export function stackZ(n: number, spread: number, T: number): number[] {
  const d = T / (n - 1) + spread * 1500
  return Array.from({ length: n }, (_, i) => (i - (n - 1) / 2) * d)
}
