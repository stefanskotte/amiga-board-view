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

function inside(h: number[], o: number[]) {
  const bb = (r: number[]) => { let a = 1e9, b = 1e9, c = -1e9, d = -1e9; for (let i = 0; i < r.length; i += 2) { a = Math.min(a, r[i]); b = Math.min(b, r[i + 1]); c = Math.max(c, r[i]); d = Math.max(d, r[i + 1]) } return [a, b, c, d] }
  const x = bb(h), y = bb(o); return x[0] > y[0] && x[1] > y[1] && x[2] < y[2] && x[3] < y[3]
}
/** Whether the edge drawing closes round the board: its largest ring takes most of the bounding box. */
export function closes(outline: number[][], q: readonly number[]) { const r = loops(outline)[0]; return !!r && area(r) > 0.5 * (q[2] - q[0]) * (q[3] - q[1]) }
/** The board's shape: its outer ring, then the holes in it; the bounding box q when the edge does not close. */
export function boardRings(outline: number[][], q: readonly number[]): number[][] {
  if (!closes(outline, q)) return [[q[0], q[1], q[2], q[1], q[2], q[3], q[0], q[3], q[0], q[1]]]
  const [outer, ...rest] = loops(outline)
  return [outer, ...rest.filter(h => inside(h, outer))]
}

/** kind: the package when it is certain (packages.py), for a shape instead of a box. */
export interface Box3 { cx: number; cy: number; w: number; l: number; a: number; h: number; cls: string; kind?: string; out?: [number, number] }
/** A part's box: centre, width along c0→c1, length along c1→c2, angle of c0→c1 (radians, board coordinates), height. */
export function boxOf(b: Body | undefined): Box3 | null {
  if (!b || !(b[6] > 0)) return null
  const [x0, y0, x1, y1, x2, y2, h, cls, kind, out] = b
  return { cx: (x0 + x2) / 2, cy: (y0 + y2) / 2, w: Math.hypot(x1 - x0, y1 - y0), l: Math.hypot(x2 - x1, y2 - y1), a: Math.atan2(y1 - y0, x1 - x0), h, cls, ...(kind ? { kind } : {}), ...(out ? { out } : {}) }
}

/** Texture coordinates of a board point on a face texture drawn by paint() through `v` (v counts from the bottom). */
export function faceUV(v: Viewport, x: number, y: number): [number, number] {
  const [X, Y] = v.toScreen(x, y)
  return [X / v.W, 1 - Y / v.H]
}

/** The copper layers from top to bottom, each with whether the data has copper on it. A board with copper on one inner
 *  layer has two (Amiga boards are two- or four-layer): the other is listed as missing rather than left out. */
export function copperLayers(d: BoardData): [number, boolean][] {
  const has = (L: number) => d.tracks.some(t => (t[1 + L] as number[]).length > 0) || d.polys.some(p => p[0] === L)
  const inner: [number, boolean][] = has(2) || has(3) ? [[2, has(2)], [3, has(3)]] : []
  return [[0, true], ...inner, [1, true]]
}
/** Heights (board units, up negative) of n copper sheets pulled apart by `spread` (0..1): together they are the board's
 *  thickness T; fully apart the sheets are 15 mm from each other. */
export function stackZ(n: number, spread: number, T: number): number[] {
  const d = T / (n - 1) + spread * 1500
  return Array.from({ length: n }, (_, i) => (i - (n - 1) / 2) * d)
}

/** The middle point of a star arc from a (on face fa: 0 top, 1 bottom; z up negative) to b. On one face the arc bows out
 *  from that face; between the faces it goes straight through the board. */
export function arcControl(ax: number, ay: number, az: number, bx: number, by: number, bz: number, fa: 0 | 1, fb: 0 | 1): [number, number, number] {
  const mx = (ax + bx) / 2, my = (ay + by) / 2
  if (fa !== fb) return [mx, my, (az + bz) / 2]
  const lift = 0.3 * Math.hypot(bx - ax, by - ay) + 300
  return fa ? [mx, my, Math.max(az, bz) + lift] : [mx, my, Math.min(az, bz) - lift]
}

/** Where a 3D model goes (data `models`): its position, turn and scale. The mesh has y up and z away from the board;
 *  the board's y runs down and its top face is towards -z, so y always flips, and z flips on the top side. A part on the
 *  bottom is turned over, as a real one is: its x flips too (a mirror image would put pin 1 on the wrong side). */
export function modelPose(x: number, y: number, deg: number, side: 0 | 1, T: number) {
  return { x, y, z: side ? T / 2 : -T / 2, a: deg * Math.PI / 180, sx: side ? -1 : 1, sy: -1, sz: side ? 1 : -1 }
}
/** A mesh's groups as flat arrays: positions (board units) and triangle indices. */
export function meshArrays(g: { p: string; i: string; i32?: boolean }) {
  const b = (s: string) => { const t = atob(s), u = new Uint8Array(t.length); for (let i = 0; i < t.length; i++) u[i] = t.charCodeAt(i); return u.buffer }
  const p = new Int16Array(b(g.p)), f = new Float32Array(p.length)
  for (let i = 0; i < p.length; i++) f[i] = p[i]
  return { pos: f, idx: g.i32 ? new Uint32Array(b(g.i)) : new Uint16Array(b(g.i)) }
}

/** Where a connection arc meets a part in 3D: on the face the part is seen from, on top of its box while the parts are shown, and
 *  down on the board when they are hidden, so the arc never hangs in the air where a chip was. at is the pin (the near end) or
 *  the part's middle; with the parts hidden and nets given, the far end goes to the part's pad on one of those nets nearest to
 *  `from`, as the 2D view draws it to the pad. */
export function arcEnd(o: { side: 0 | 1; th: boolean; pads: { x: number; y: number; net: number }[] }, face: 0 | 1, T: number, parts: boolean,
  boxH: number, at: [number, number], nets: number[] | null, from: [number, number] | null): [number, number, number] {
  let [x, y] = at
  if (!parts && nets && from) {
    let best = Infinity
    for (const p of o.pads) if (nets.includes(p.net)) { const d = Math.hypot(p.x - from[0], p.y - from[1]); if (d < best) { best = d; x = p.x; y = p.y } }
  }
  const h = parts && !(o.th && face !== o.side) ? boxH : 0
  return [x, y, (T / 2 + h) * (face ? 1 : -1)]
}
