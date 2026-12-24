import type { Model, PadM, PartM } from './model'
import { natural } from './search'
import type { Viewport } from './view'

/** A part at the other end: the nets it shares and its own pins on them. */
export interface StarDest { part: PartM; nets: number[]; pads: PadM[] }
/** dests: parts sharing a known signal, most shared first. left: power nets left out. unconnected: pins with no known net.
 *  pin: the pin the star is narrowed to, if any. */
export interface Star { dests: StarDest[]; left: number[]; unconnected: number; pin: PadM | null; pair?: Pair; withPower?: boolean }
/** One signal two parts share: the pins on each side. */
export interface PairRow { net: number; a: PadM[]; b: PadM[]; power: boolean }
/** Everything that connects part a to part b directly, from the source nets only. unknownA/B: pins with no known net,
 *  which might connect anywhere, so they are counted, not guessed. */
export interface Pair { a: PartM; b: PartM; rows: PairRow[]; unknownA: number; unknownB: number }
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

/** The direct connections between two parts: every net they share, signals first in natural order, then power. */
export function pair(m: Model, a: PartM, b: PartM, power: Set<number>): Pair {
  const on = (p: PartM) => { const by = new Map<number, PadM[]>(); for (const d of p.pads) if (d.net >= 0) by.set(d.net, [...by.get(d.net) ?? [], d]); return by }
  const A = on(a), B = on(b), name = (n: number) => m.data.nets[n], byPin = (x: PadM, y: PadM) => natural(x.n, y.n)
  const rows = [...A].filter(([n]) => B.has(n)).map(([net, pa]): PairRow => ({ net, a: pa.sort(byPin), b: B.get(net)!.sort(byPin), power: power.has(net) }))
    .sort((x, y) => +x.power - +y.power || natural(name(x.net), name(y.net)))
  return { a, b, rows, unknownA: a.pads.filter(d => d.net < 0).length, unknownB: b.pads.filter(d => d.net < 0).length }
}
/** A pair as a star with the one other part, so the board and 3D draw it like any star; power drawn only when shown. */
export function pairStar(p: Pair, withPower: boolean): Star {
  const rows = p.rows, dest = rows.length ? [{ part: p.b, nets: rows.map(r => r.net), pads: rows.flatMap(r => r.b) }] : []
  return { dests: dest, left: withPower ? [] : rows.filter(r => r.power).map(r => r.net), unconnected: p.unknownA, pin: null, pair: p, withPower }
}

/** The signals a pair shares, power and ground left out, each with a colour of its own (the palette in turn, so neighbouring
 *  rows differ): the board draws them like followed signals, and the pair's rows show the same colour. */
export function pairNets(p: Pair, colours: string[]): { n: number; c: string }[] {
  return p.rows.filter(r => !r.power).map((r, i) => ({ n: r.net, c: colours[i % colours.length] }))
}

export const centre = (p: PartM): [number, number] => [(p.bb[0] + p.bb[2]) / 2, (p.bb[1] + p.bb[3]) / 2]

/** The lines to draw, in board units: centre to centre, or, narrowed to a pin, from that pin to each matching pin. */
export function segments(s: Star, from: PartM): [number, number, number, number, StarDest][] {
  if (s.pair) {   // each pin of the open part to the nearest pin on the other part on the same signal
    const d = s.dests[0]; if (!d) return []
    return s.pair.rows.filter(r => s.withPower || !r.power).flatMap(r => r.a.map((a): [number, number, number, number, StarDest] => {
      let q = r.b[0]; for (const t of r.b) if (Math.hypot(t.x - a.x, t.y - a.y) < Math.hypot(q.x - a.x, q.y - a.y)) q = t
      return [a.x, a.y, q.x, q.y, d]
    }))
  }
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
  else if (!s.pair) {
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
