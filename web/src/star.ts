import type { Model, PadM, PartM } from './model'
import { natural } from './search'
import type { Viewport } from './view'

export interface StarDest { part: PartM; nets: number[] }
/** dests: parts sharing a known signal, most shared first. left: power nets left out. unconnected: pins with no net in the source. */
export interface Star { dests: StarDest[]; left: number[]; unconnected: number }
export interface StarOptions { power: Set<number>; withPower: boolean; pin?: PadM | null }

/** Lines from a part to every part it shares a signal with. Only nets from the source design count; nothing is inferred. */
export function star(m: Model, p: PartM, o: StarOptions): Star {
  const pin = o.pin && o.pin.part === p ? o.pin : null
  const by = new Map<PartM, Set<number>>(), left = new Set<number>(), seen = new Set<number>()
  let unconnected = 0
  for (const d of pin ? [pin] : p.pads) {
    if (d.net < 0) { unconnected++; continue }
    if (!pin && !o.withPower && o.power.has(d.net)) { left.add(d.net); continue }
    if (seen.has(d.net)) continue
    seen.add(d.net)
    for (const q of m.nets[d.net].pins) if (q.part !== p) {
      const s = by.get(q.part); s ? s.add(d.net) : by.set(q.part, new Set([d.net]))
    }
  }
  const name = (n: number) => m.data.nets[n]
  const dests = [...by].map(([part, s]) => ({ part, nets: [...s].sort((a, b) => natural(name(a), name(b))) }))
    .sort((a, b) => b.nets.length - a.nets.length || natural(a.part.ref, b.part.ref))
  return { dests, left: [...left].sort((a, b) => a - b), unconnected }
}

export const centre = (p: PartM): [number, number] => [(p.bb[0] + p.bb[2]) / 2, (p.bb[1] + p.bb[3]) / 2]

/** Line width in screen pixels for a number of shared signals. */
export const weight = (n: number) => Math.min(8, 1.5 + 1.3 * (Math.sqrt(n) - 1))

/** The destination whose line passes within tol pixels of (x, y), nearest first. */
export function hitLine(s: Star, from: PartM, v: Viewport, x: number, y: number, tol = 5): StarDest | null {
  const [ax, ay] = v.toScreen(...centre(from))
  let best: StarDest | null = null, bd = tol
  for (const d of s.dests) {
    const [bx, by] = v.toScreen(...centre(d.part)), dx = bx - ax, dy = by - ay, L = dx * dx + dy * dy
    const t = L ? Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / L)) : 0
    const e = Math.hypot(x - ax - t * dx, y - ay - t * dy)
    if (e <= bd) { bd = e; best = d }
  }
  return best
}
