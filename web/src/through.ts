import type { Model, PadM, PartM } from './model'
import { kindOf } from './names'
import { natural } from './search'
import type { BoardData } from './types'

/** Following a signal through series parts (a resistor, ferrite, inductor or diode, or a resistor pack whose wiring
 *  inside is known) to the net beyond. Only what the data says: a pin with no known net, a pack whose pairing is not
 *  known, and power and ground all stop it, and each stop says why. Pure: no DOM. */

export type Wiring = NonNullable<BoardData['packs']>[number][1]
export interface Packs { wiring: Map<string, Wiring>; fileOrder: boolean }
export type SeriesKind = 'resistor' | 'ferrite' | 'inductor' | 'diode' | 'pack'
/** One step through a part: from a pin on fromNet to the part's other pin, on net, depth steps from the followed signal. */
export interface Hop { net: number; via: PartM; from: PadM; to: PadM; depth: number; fromNet: number }
/** A series part on the way that passes nothing on, and why. */
export interface Stop { part: PartM; pin: PadM; why: string; depth: number }
/** hops in the order found, nets each reached net once (nearest first), stops one per part. */
export interface Through { hops: Hop[]; nets: number[]; stops: Stop[] }

export const packWiring = (d: Pick<BoardData, 'packs' | 'pin_names'>): Packs =>
  ({ wiring: new Map((d.packs ?? []).map(([r, w]) => [r, w])), fileOrder: d.pin_names === 'file-order' })

const PACK = new Set(['RP', 'RN', 'RA', 'RR', 'RM', 'AR', 'RPF'])
const CAP = /(\d\s*[pnuµ]F?\b|pF|nF|uF|µF|capacitor)/i
const isRes = (v: string, bare: boolean) => !CAP.test(v) && (/(resistor|ohm|Ω)/i.test(v) || /^\s*\d+([.,]\d+)?\s*[kKmMR]\d*\s*$/.test(v) || (bare && /^\s*\d+([.,]\d+)?\s*$/.test(v)))
/** A part value that says ferrite bead ("Ferrite_Bead", "bead", or just "FB"). */
export const isBead = (v: string) => /(ferrite|bead|^\s*FB\s*$)/i.test(v)

/** What kind of series part this is, or null when it is not one (or its kind cannot be told). By reference letters: R, FB,
 *  L and D with two pins; resistor packs (RP, RN ... or an R with more pins). E and ER parts (EMI parts: resistors, ferrites
 *  or capacitors) only when their value says what they are. */
export function seriesKind(p: Pick<PartM, 'ref' | 'val' | 'pads'>): SeriesKind | null {
  const k = /^([A-Za-z]+)\d/.exec(p.ref)?.[1].toUpperCase(), n = p.pads.length
  if (!k) return null
  if (PACK.has(k) || (k === 'R' && n > 2)) return n > 2 ? 'pack' : null
  if (n !== 2) return null
  if (k === 'R') return 'resistor'
  if (k === 'FB') return 'ferrite'
  if (k === 'L') return 'inductor'
  if (k === 'D') return 'diode'
  if (k === 'E' || k === 'ER') return isBead(p.val) ? 'ferrite' : isRes(p.val, k === 'ER') ? 'resistor' : null
  return null
}

const WHY: Record<Exclude<Wiring, 'adjacent' | 'opposite'>, string> = {
  bussed: 'bussed: all its resistors share one pin, so no pin passes to another',
  terminator: 'terminator: each pin goes to power and to ground through its own resistors',
  unfitted: 'not fitted on this design',
}
export const NOT_KNOWN = 'pairing not known: which of its pins are joined inside is not in this board\'s data'

/** Which pin joins which through the part, both ways; { why } for a pack that passes nothing; null for no series part. */
export function partners(p: PartM, packs: Packs): { pairs: Map<PadM, PadM> } | { why: string } | null {
  const kind = seriesKind(p); if (!kind) return null
  const pairs = new Map<PadM, PadM>()
  if (kind !== 'pack') { const [a, b] = p.pads; pairs.set(a, b).set(b, a); return { pairs } }
  const w = packs.wiring.get(p.ref)
  if (!w) return { why: NOT_KNOWN }
  if (w !== 'adjacent' && w !== 'opposite') return { why: WHY[w] }
  if (packs.fileOrder) return { why: 'its pads are numbered in file order, so its pin pairs cannot be told' }
  const N = p.pads.length, by = new Map(p.pads.map(d => [d.n, d]))
  if (N % 2 || [...by.keys()].some(n => !(+n >= 1 && +n <= N && String(+n) === n)) || by.size !== N) return { why: NOT_KNOWN }
  for (let i = 1; i <= N; i++) {
    const j = w === 'adjacent' ? (i % 2 ? i + 1 : i - 1) : N + 1 - i
    pairs.set(by.get(String(i))!, by.get(String(j))!)
  }
  return { pairs }
}

/** From a followed signal through series parts, depth steps at most (1 by default in the viewer). Never from or into
 *  power and ground; never through a pin with no known net (unknown or disputed); each net reached once. */
export function through(m: Model, start: number, o: { power: Set<number>; packs: Packs; depth: number }): Through {
  const out: Through = { hops: [], nets: [], stops: [] }
  if (start < 0 || o.power.has(start)) return out
  const seen = new Set([start]), stopped = new Set<PartM>(), cache = new Map<PartM, ReturnType<typeof partners>>()
  const stop = (part: PartM, pin: PadM, why: string, depth: number) => { if (!stopped.has(part)) { stopped.add(part); out.stops.push({ part, pin, why, depth }) } }
  let front = [start]
  for (let depth = 1; depth <= o.depth && front.length; depth++) {
    const next: number[] = []
    for (const net of front) {
      for (const from of [...m.nets[net].pins].sort((a, b) => natural(a.part.ref, b.part.ref) || natural(a.n, b.n))) {
        if (!cache.has(from.part)) cache.set(from.part, partners(from.part, o.packs))
        const pr = cache.get(from.part); if (!pr) continue
        if ('why' in pr) { stop(from.part, from, pr.why, depth); continue }
        const to = pr.pairs.get(from)
        if (!to || to.net === net) continue
        if (to.net < 0) { stop(from.part, to, `${m.pin} ${to.n} has no known connection (unknown or disputed)`, depth); continue }
        if (o.power.has(to.net)) { stop(from.part, to, `${m.pin} ${to.n} is on ${m.data.nets[to.net]}: power or ground, not followed`, depth); continue }
        if (seen.has(to.net) && !next.includes(to.net)) continue   // back where it came from, or reached already
        out.hops.push({ net: to.net, via: from.part, from, to, depth, fromNet: net })
        if (!seen.has(to.net)) { seen.add(to.net); next.push(to.net); out.nets.push(to.net) }
      }
    }
    front = next
  }
  return out
}

/** The parts on every one of the given signals (two or more), with their pins on each: chips, connectors, then the rest. */
export function shared(m: Model, nets: number[]): { part: PartM; pins: PadM[][] }[] {
  if (nets.length < 2) return []
  const on = nets.map(n => { const by = new Map<PartM, PadM[]>(); for (const d of m.nets[n].pins) by.set(d.part, [...by.get(d.part) ?? [], d]); return by })
  return [...on[0].keys()].filter(p => on.every(by => by.has(p)))
    .sort((a, b) => kindOf(a.ref) - kindOf(b.ref) || natural(a.ref, b.ref))
    .map(part => ({ part, pins: on.map(by => by.get(part)!.sort((x, y) => natural(x.n, y.n))) }))
}

/** The switch and how many hops, kept in localStorage like the other view options; never in links. */
export const THROUGH_KEY = 'abv-through'
type KV = Pick<Storage, 'getItem' | 'setItem'> | null
export function throughPref(kv: KV): { on: boolean; depth: number } {
  try {
    const v = JSON.parse(kv?.getItem(THROUGH_KEY) ?? 'null')
    if (v && typeof v.on === 'boolean' && [1, 2, 3].includes(v.depth)) return { on: v.on, depth: v.depth }
  } catch { /* the default */ }
  return { on: false, depth: 1 }
}
export function setThroughPref(kv: KV, v: { on: boolean; depth: number }) { try { kv?.setItem(THROUGH_KEY, JSON.stringify(v)) } catch { /* not kept */ } }
