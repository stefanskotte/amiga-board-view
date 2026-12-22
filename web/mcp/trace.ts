/** Following a signal from a pin until it reaches chips and connectors, and comparing a dead path with a working one.
 *  Every step is a fact of the netlist: this part has pins on both signals. Whether the signal itself gets through depends
 *  on the part, so each step says what kind it is. Never through a chip, along a supply, or through a pack whose wiring is
 *  not known. */
import type { Model, PadM, PartM } from '../src/model'
import { natural } from '../src/search'
import { packWiring, partners, seriesKind, type Packs } from '../src/through'
import { roleOf, type Role } from './roles'
import { AskError, chips, isRail, partLine, pinInfo, signalOf, type Point, type Signal } from './board'

/** A signal on more pins than this is a bus or a shared line: it is reported, not followed further. */
export const BUSY = 14
/** The most rows of a list in an answer; and a starting signal on more pins than LONG is not followed. */
const ROWS = 60, LONG = 100
export interface Hop { through: string; ref: string; kind: string; from_pin: string; to_pin: string; from_signal: string }
export interface Reached { step: number; signal: Signal; by: Hop | null; parts: string[] }
export interface End extends Partial<Role> { part: string; pin: string; signal: string; step: number }
export interface Trace {
  from: string; start: ReturnType<typeof pinInfo> | Signal
  signals: Reached[]; ends: End[]; supplies: { supply: string; through: string; from_signal: string }[]; stopped: { at: string; why: string }[]
}
/** The same with the parts themselves, for comparing. */
interface Walk extends Trace { touched: Map<PartM, number>; rails: Map<number, PartM[]>; nets: Set<number>; endPins: Map<PartM, Set<string>> }

/** The pins a part may carry a signal to from one of its pins, and as what; why not when it cannot be told; null: not followed. */
const FILTER = /^(E|ER|EMI|LF|FB|F|FU)\d/i, CAP = /^\s*\d+([.,]\d+)?\s*[pnuµ]F?\b/i
export function crossing(m: Model, p: PartM, from: PadM, packs: Packs): { kind: string; to: PadM[] } | { why: string } | null {
  const pr = partners(p, packs)
  if (pr && 'why' in pr) return pr
  if (pr) { const to = pr.pairs.get(from), k = seriesKind(p)!; return to ? { kind: k === 'pack' ? 'resistor pack' : k === 'diode' ? 'diode (one way; the data does not say which)' : k, to: [to] } : null }
  // by pin number: a pin can be drawn as two pads (the A500+'s beads)
  const rest = p.pads.filter((d, i) => d.n !== from.n && p.pads.findIndex(x => x.n === d.n && x.net === d.net) === i), pins = new Set(p.pads.map(d => d.n)).size
  if (/^Q\d/i.test(p.ref)) return pins === 3 ? { kind: 'transistor (a new signal on its other pins; which pin is the base is not in the data)', to: rest } : null
  const signals = rest.filter(d => d.net !== from.net && !isRail(m, d.net))
  if (pins === 3 && signals.length === 1 && signals[0].net >= 0 && rest.some(d => isRail(m, d.net)) && FILTER.test(p.ref))
    return { kind: 'three-pin filter (its third pin is on a supply or ground; that the other two are its way through is how such filters are made, not in the data)', to: signals }
  if (pins !== 2 || !rest.length) return signals.length ? { why: `${partLine(m, p)} has ${pins} pins, and how they join inside is not in the data. Its other pins: ${signals.slice(0, 8).map(d => `${d.n} ${d.net < 0 ? 'unknown' : signalOf(m, d.net).name}`).join(', ')}${signals.length > 8 ? ' and more' : ''}. Trace from one of them to go on.` } : null
  if (/^X?C\d/i.test(p.ref) || (FILTER.test(p.ref) && CAP.test(p.val))) return { kind: 'capacitor (passes changes, blocks DC)', to: rest }
  if (/^X?JP\d|^SW\d/i.test(p.ref)) return { kind: 'jumper or switch (joins them only when closed)', to: rest }
  if (FILTER.test(p.ref)) return { kind: p.val ? 'filter, fuse or bead (see its value)' : 'filter, fuse or bead (the data does not say what is fitted)', to: rest }
  return { why: `${partLine(m, p)} joins on to ${rest[0].net < 0 ? 'an unknown signal' : signalOf(m, rest[0].net).name}, but what kind of part it is cannot be told from the data.` }
}

function walk(m: Model, p: Point, depth: number): Walk {
  const packs = packWiring(m.data), noted = new Set<PartM>(), order = (a: PadM, b: PadM) => natural(a.part.ref, b.part.ref) || natural(a.n, b.n)
  const out: Walk = { from: p.label, start: p.pad ? pinInfo(m, p.pad) : signalOf(m, p.net), signals: [], ends: [], supplies: [], stopped: [], touched: new Map(), rails: new Map(), nets: new Set(), endPins: new Map() }
  if (p.net < 0) { out.stopped.push({ at: p.label, why: pinInfo(m, p.pad!).why! }); return out }
  const name = (n: number) => signalOf(m, n).name, touch = (o: PartM, s: number) => { if (!out.touched.has(o)) out.touched.set(o, s) }
  if (isRail(m, p.net)) { out.signals.push({ step: 0, signal: signalOf(m, p.net), by: null, parts: [] }); out.stopped.push({ at: name(p.net), why: 'This is a supply or ground, which joins most of the board: use get_signal for its pins.' }); return out }
  let front: [number, Hop | null][] = [[p.net, null]]; out.nets.add(p.net)
  for (let step = 0; front.length; step++) {
    const next: [number, Hop | null][] = []
    for (const [n, by] of front) {
      const pins = [...m.nets[n].pins].sort(order), refs = [...new Set(pins.map(d => partLine(m, d.part)))]
      out.signals.push({ step, signal: signalOf(m, n), by, parts: refs.slice(0, 20).concat(refs.length > 20 ? [`and ${refs.length - 20} more`] : []) })
      const busy = pins.length > (step ? BUSY : LONG)
      if (busy) { out.stopped.push({ at: name(n), why: `${pins.length} pins share this signal, so it is not followed further: trace it on its own if it matters.` }); continue }
      for (const d of pins) {
        const o = d.part
        if (chips(o)) {
          touch(o, step); out.ends.push({ part: partLine(m, o), pin: d.n, signal: name(n), step, ...roleOf(m, o.ref, d.n) })
          out.endPins.set(o, (out.endPins.get(o) ?? new Set()).add(d.n)); continue
        }
        const c = crossing(m, o, d, packs); touch(o, step)
        if (!c) continue
        if ('why' in c) { if (noted.has(o)) continue; noted.add(o); out.stopped.push({ at: `${o.ref}.${d.n}`, why: c.why }); continue }
        for (const to of c.to) {
          if (to.net === n) continue
          if (to.net < 0) { out.stopped.push({ at: `${o.ref}.${to.n}`, why: pinInfo(m, to).why! }); continue }
          if (isRail(m, to.net)) {
            const l = out.rails.get(to.net) ?? []; if (!l.includes(o)) { out.rails.set(to.net, [...l, o]); out.supplies.push({ supply: name(to.net), through: partLine(m, o), from_signal: name(n) }) }
            continue
          }
          if (out.nets.has(to.net)) continue
          if (step >= depth) { out.stopped.push({ at: `${o.ref}.${to.n}`, why: `More beyond: the trace stops after ${depth} parts in a row. Trace from here to go on.` }); continue }
          out.nets.add(to.net)
          next.push([to.net, { through: partLine(m, o), ref: o.ref, kind: c.kind, from_pin: d.n, to_pin: to.n, from_signal: name(n) }])
        }
      }
    }
    front = next
  }
  return out
}
/** Long lists cut to ROWS, each cut said in stopped. */
function cut(t: Pick<Trace, 'ends' | 'supplies' | 'stopped'>) {
  const more = (what: string, n: number) => n > ROWS ? [{ at: what, why: `${n - ROWS} more are left out here: trace from a pin nearer to the question.` }] : []
  return { ends: t.ends.slice(0, ROWS), supplies: t.supplies.slice(0, ROWS), stopped: [...t.stopped.slice(0, ROWS), ...more('ends', t.ends.length), ...more('supplies', t.supplies.length), ...more('stopped', t.stopped.length)] }
}
export function trace(m: Model, p: Point, depth: number): Trace {
  const { touched, rails, nets, endPins, ...t } = walk(m, p, depth); void touched; void rails; void nets; void endPins
  return { ...t, ...cut(t) }
}

export interface Suspect { part: string; on: string[]; pins?: string[] }
/** What the dead paths have that the working ones do not, and what they share. Facts only: which parts are on which path. */
export function compare(m: Model, dead: Point[], working: Point[], depth: number) {
  for (const p of [...dead, ...working]) {
    if (p.net < 0) throw new AskError(`${p.label} cannot be compared: ${pinInfo(m, p.pad!).why} Compare another pin, or leave it out.`)
    if (isRail(m, p.net)) throw new AskError(`${p.label} is on ${signalOf(m, p.net).name}, a supply or ground: compare signal pins.`)
  }
  const D = dead.map(p => walk(m, p, depth)), W = working.map(p => walk(m, p, depth)), all = [...D, ...W]
  const on = (o: PartM, ws: Walk[]) => ws.filter(w => w.touched.has(o)), near = (o: PartM) => Math.min(...all.flatMap(w => w.touched.get(o) ?? []))
  const row = (o: PartM, ws: Walk[]): Suspect => {
    const pins = [...new Set(ws.flatMap(w => [...w.endPins.get(o) ?? []].map(n => `${n} (${w.from})`)))]
    return { part: partLine(m, o), on: on(o, ws).map(w => w.from), ...pins.length ? { pins } : {} }
  }
  const parts = [...new Set(all.flatMap(w => [...w.touched.keys()]))].sort((a, b) => on(b, D).length - on(a, D).length || near(a) - near(b) || natural(a.ref, b.ref))
  const rails = [...new Set(all.flatMap(w => [...w.rails.keys()]))], feeds = (n: number, ws: Walk[]) => ws.filter(w => w.rails.has(n))
  const rail = (n: number, ws: Walk[]) => ({ supply: signalOf(m, n).name, on: feeds(n, ws).map(w => w.from), through: [...new Set(feeds(n, ws).flatMap(w => w.rails.get(n)!.map(o => o.ref)))].sort(natural) })
  const strip = ({ touched, rails, nets, endPins, ...t }: Walk) => { void touched; void rails; void nets; void endPins; return { from: t.from, start: t.start, path: t.signals.map(s => s.by ? `${s.by.ref} (${s.by.kind}) → ${s.signal.name}` : s.signal.name), ...cut(t) } }
  return {
    only_on_dead: parts.filter(o => on(o, D).length && !on(o, W).length).slice(0, ROWS).map(o => row(o, D)),
    on_both: parts.filter(o => on(o, D).length && on(o, W).length).slice(0, ROWS).map(o => row(o, all)),
    supplies_only_on_dead: rails.filter(n => feeds(n, D).length && !feeds(n, W).length).map(n => rail(n, D)),
    supplies_on_both: rails.filter(n => feeds(n, D).length && feeds(n, W).length).map(n => rail(n, all)),
    dead: D.map(strip), working: W.map(strip),
  }
}
