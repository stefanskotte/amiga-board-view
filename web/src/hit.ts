import { boxOf } from './board3d'
import { layerOn, padOn, throughOn, type Copper } from './copper'
import { BUCKET, key, type Model, type PadM, type PartM } from './model'
import type { Viewport } from './view'

/** The pad under a screen point on the visible side, or null. `slop` is in screen pixels (4 mouse, 12 touch).
 *  copper: the copper layers shown (copper.ts); a pad on a hidden layer is never found. */
export function hitPad(m: Model, v: Viewport, X: number, Y: number, slop = 4, copper?: Copper): PadM | null {
  const [x, y] = v.toBoard(X, Y), e = slop / v.k
  const cand = new Set<PadM>()
  for (const a of [-e, 0, e]) for (const b of [-e, 0, e])
    for (const d of m.grid.get(key(Math.floor((x + a) / BUCKET), Math.floor((y + b) / BUCKET))) ?? []) cand.add(d)
  let best: PadM | null = null, bd = 1e9
  for (const d of cand) {
    if (d.L !== 2 && d.L !== v.side || !padOn(copper, d.L)) continue
    const r = d.a * Math.PI / 180, dx = x - d.x, dy = y - d.y
    const u = dx * Math.cos(r) - dy * Math.sin(r), w = dx * Math.sin(r) + dy * Math.cos(r)
    const out = Math.hypot(Math.max(0, Math.abs(u) - d.w / 2), Math.max(0, Math.abs(w) - d.h / 2))
    const score = out * 1e3 + Math.hypot(dx, dy)
    if (out <= e && score < bd) { bd = score; best = d }
  }
  return best
}

/** The net of a via (any side) or a track on the visible side under a screen point, or -1. Nothing on a hidden copper layer. */
export function hitTrack(m: Model, v: Viewport, X: number, Y: number, copper?: Copper): number {
  const [x, y] = v.toBoard(X, Y), e = 4 / v.k
  if (throughOn(copper)) for (const [vx, vy, dia, net] of m.data.vias) if (net >= 0 && Math.hypot(vx - x, vy - y) < dia / 2 + e) return net
  if (!layerOn(copper, v.side)) return -1
  let best = -1, bd = 1e9
  for (const t of m.data.tracks) {
    if (t[0] < 0) continue
    const s = t[1 + v.side] as number[]
    for (let i = 0; i < s.length; i += 5) {
      const ax = s[i], ay = s[i + 1], dx = s[i + 2] - ax, dy = s[i + 3] - ay, l = dx * dx + dy * dy
      const u = l ? Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / l)) : 0
      const d = Math.hypot(ax + u * dx - x, ay + u * dy - y) - s[i + 4] / 2
      if (d < e && d < bd) { bd = d; best = t[0] }
    }
  }
  return best
}

/** The part whose body is under a screen point on the visible side (its body box, or its pads' box when it has
 *  none), the smallest when several overlap, or null. For a click between a part's pins. */
export function hitPart(m: Model, v: Viewport, X: number, Y: number): PartM | null {
  const [x, y] = v.toBoard(X, Y)
  let best: PartM | null = null, ba = Infinity
  for (const o of m.parts) {
    if (!o.th && o.side !== v.side) continue
    const b = boxOf(o.body); let inside: boolean, area: number
    if (b) {
      const dx = x - b.cx, dy = y - b.cy, c = Math.cos(b.a), s = Math.sin(b.a)
      inside = Math.abs(dx * c + dy * s) <= b.w / 2 && Math.abs(-dx * s + dy * c) <= b.l / 2; area = b.w * b.l
    } else {
      const q = o.bb; inside = x >= q[0] && x <= q[2] && y >= q[1] && y <= q[3]; area = (q[2] - q[0]) * (q[3] - q[1])
    }
    if (inside && area < ba) { ba = area; best = o }
  }
  return best
}
