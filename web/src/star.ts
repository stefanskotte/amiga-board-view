import type { Model, PadM, PartM } from './model'
import { natural } from './search'
import type { Viewport } from './view'

/** A part at the other end: the nets it shares and its own pins on them. */
export interface StarDest { part: PartM; nets: number[]; pads: PadM[] }
/** dests: parts sharing a known signal, most shared first. left: power nets left out. unconnected: pins with no known net.
 *  pin: the pin the star is narrowed to, if any. */
export interface Star { dests: StarDest[]; left: number[]; unconnected: number; pin: PadM | null }
export interface StarOptions { power: Set<number>; withPower: boolean; pin?: PadM | null }

/** Lines from a part to every part it shares a signal with. Only nets from the source design count; nothing is inferred. */
export function star(m: Model, p: PartM, o: StarOptions): Star {
  const pin = o.pin && o.pin.part === p ? o.pin : null
  const by = new Map<PartM, { nets: Set<number>; pads: PadM[] }>(), left = new Set<number>(), seen = new Set<number>()
  let unconnected = 0
  for (const d of pin ? [pin] : p.pads) {
    if (d.net < 0) { unconnected++; continue }
    if (!pin && !o.withPower && o.power.has(d.net)) { left.add(d.net); continue }
    if (seen.has(d.net)) continue
    seen.add(d.net)
    for (const q of m.nets[d.net].pins) if (q.part !== p) {
      const e = by.get(q.part) ?? { nets: new Set<number>(), pads: [] }
      e.nets.add(d.net); e.pads.push(q); by.set(q.part, e)
    }
  }
  const name = (n: number) => m.data.nets[n]
  const dests = [...by].map(([part, e]) => ({ part, nets: [...e.nets].sort((a, b) => natural(name(a), name(b))), pads: e.pads.sort((a, b) => natural(a.n, b.n)) }))
    .sort((a, b) => b.nets.length - a.nets.length || natural(a.part.ref, b.part.ref))
  return { dests, left: [...left].sort((a, b) => a - b), unconnected, pin }
}

export const centre = (p: PartM): [number, number] => [(p.bb[0] + p.bb[2]) / 2, (p.bb[1] + p.bb[3]) / 2]

/** The lines to draw, in board units: centre to centre, or, narrowed to a pin, from that pin to each matching pin. */
export function segments(s: Star, from: PartM): [number, number, number, number, StarDest][] {
  if (s.pin) { const a = s.pin; return s.dests.flatMap(d => d.pads.map((q): [number, number, number, number, StarDest] => [a.x, a.y, q.x, q.y, d])) }
  const [ax, ay] = centre(from)
  return s.dests.map(d => [ax, ay, ...centre(d.part), d])
}

/** Line width in screen pixels for a number of shared signals. */
export const weight = (n: number) => Math.min(8, 1.5 + 1.3 * (Math.sqrt(n) - 1))

/** The destination whose line passes within tol pixels of (x, y), nearest first. Points on the open part itself
 *  (or right at the chosen pin) are not on any line: every line starts there. */
export function hitLine(s: Star, from: PartM, v: Viewport, x: number, y: number, tol = 5): StarDest | null {
  if (s.pin) { const [px, py] = v.toScreen(s.pin.x, s.pin.y); if (Math.hypot(x - px, y - py) < 8) return null }
  else {
    const a = v.toScreen(from.bb[0], from.bb[1]), b = v.toScreen(from.bb[2], from.bb[3])
    if (x > Math.min(a[0], b[0]) - 4 && x < Math.max(a[0], b[0]) + 4 && y > Math.min(a[1], b[1]) - 4 && y < Math.max(a[1], b[1]) + 4) return null
  }
  let best: StarDest | null = null, bd = tol
  for (const [x1, y1, x2, y2, d] of segments(s, from)) {
    const [ax, ay] = v.toScreen(x1, y1), [bx, by] = v.toScreen(x2, y2), dx = bx - ax, dy = by - ay, L = dx * dx + dy * dy
    const t = L ? Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / L)) : 0
    const e = Math.hypot(x - ax - t * dx, y - ay - t * dy)
    if (e < bd) { bd = e; best = d }
  }
  return best
}
