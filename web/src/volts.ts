/** The voltage a working board should show on a signal, as far as the board itself tells it: a supply by its name, or what
 *  the resistors on a signal set. Nothing is assumed about a chip, a transistor or what is plugged in: whatever else is on
 *  the signal is named, and where the parts or connections are not all known there is no voltage. Pure: no DOM. */
import type { Model, PadM, PartM } from './model'
import { displayName, kindOf } from './names'
import { natural } from './search'
import { isBead, packWiring, partners, seriesKind, type Packs } from './through'

/** supply: a supply or ground. set: only resistors, capacitors and inputs are on it, so this is what it should be.
 *  idle: what the resistors make it while nothing else drives it; others can. */
export interface Volts { v: number; kind: 'supply' | 'set' | 'idle'
  /** Why: the parts it comes from. */
  why: string
  /** idle: what else is on the signal and may hold it elsewhere, chips first. */
  others: string[] }

/** Also the bead sizes some parts lists give ("FB200"). */
const bead = (v: string) => isBead(v) || /^\s*FB\s*\d+/i.test(v)
/** A part's resistance in ohms from its value ("4K7", "Resistor, Chip, 1/8W, 5%, 1.0K Ohm (1206)", "68 (isolated, pack)"), or null. */
export function ohms(val: string): number | null {
  const v = val.replace(/,(?=\d)/g, '.'), mul: Record<string, number> = { k: 1e3, K: 1e3, M: 1e6, R: 1, r: 1 }
  if (/\d\s*\/\s*\d+\s*(ohm|term)|[pnuµ]F\b|\d\s*[pnuµ]\b|\bH\b|\d[uµmn]H\b|@|\bNF\b|\bDNP\b|not (fitted|used)|no ?pop/i.test(v) || bead(v)) return null
  let m = /(?<![\w./])(\d+)([kKMRr])(\d+)(?!\w)/.exec(v); if (m) return +`${m[1]}.${m[3]}` * mul[m[2]]
  m = /(?<![\w./])(\d+(?:\.\d+)?)\s*([kKM])?\s*(?:ohms?|Ω)/i.exec(v); if (m) return +m[1] * (m[2] ? mul[m[2]] ?? 1e3 : 1)
  m = /(?<![\w./])(\d+(?:\.\d+)?)\s*([kKMR])(?=$|[\s,(x_-])/.exec(v); if (m) return +m[1] * mul[m[2]]
  m = /^\s*(\d+(?:\.\d+)?)\s*(?=$|\(|1\/\d+W|0?\.\d+W)/.exec(v); return m ? +m[1] : null
}

const GROUND = /^(.*\/)?_?([ADST]_?)?(GND|GROUND|VSS|EARTH)([ _].*)?$/i
/** The voltage a supply's own name gives: +5V_USER, -12V, V3_3, +5V (U1 - U2). Not one that only looks like it (VREF, +AV). */
export function railName(name: string): number | null {
  if (GROUND.test(name)) return 0
  const m = /^(?:.*\/)?([+-])(\d+)(?:V(\d+)?|\.(\d+)V)(?![A-Za-z0-9])|^(?:.*\/)?([+-])(\d+)V(?=JOY\b)/.exec(name) ?? null
  if (m) return +`${m[1] ?? m[5]}${m[2] ?? m[6]}.${m[3] ?? m[4] ?? 0}`
  const v = /^V(\d+)(?:_(\d+))?$/.exec(name); return v ? +`${v[1]}.${v[2] ?? 0}` : null
}
/** Chips that run on 5 V only: what tells a VCC's voltage. Logic by its value; Commodore's chips, the 68000 and the bipolar PALs by their kind. */
const FIVE = /74(F|LS|ALS|AS|S|HCT|ACT|FCT|AHCT|ABT)\d/i, FIVE_KIND = /^(pal-|83\d\d|8520|5719|68000)/

/** At most this many ohms in the way, a supply is the same supply behind it. */
const FEED = 10
const isR = (r: string) => /^R\d/i.test(r), wire = (p: PartM) => /^(FB|L)\d/i.test(p.ref) || (/^(E|ER|EMI)\d/i.test(p.ref) && bead(p.val))
const cap = (p: PartM) => /^X?(C|EC|CE|CP|CA|TC|VC)\d/i.test(p.ref) || /^E\d+C/i.test(p.ref) || /(\d\s*[pnuµ]F?\b|\d\s*[pnu]F|capacitor)/i.test(p.val) && /^E/i.test(p.ref)
const passive = (p: PartM) => /^(TP|H|MH|MTG|LOGO|FID)\d/i.test(p.ref)

type Link = { to: number; ohm: number | null; part: PartM }
type Way = { links: Link[] } | { bad: true } | { other: string; diode?: PadM[]; unsure?: boolean } | null
const pinName = (d: PadM) => `${d.part.ref}.${d.n}`

export function voltages(m: Model): Map<number, Volts> {
  const d = m.data, packs: Packs = packWiring(d), out = new Map<number, Volts>(), N = d.nets.length
  const name = (n: number) => displayName(d, n) ?? d.nets[n], power = new Set([...d.power ?? [], ...d.plane_nets ?? []])
  const role = (x: PadM) => { const c = d.chips; return c?.kinds[c.on[x.part.ref]]?.pins[x.n]?.[1] }
  const bySize = [...m.nets.keys()].sort((a, b) => m.nets[b].pins.length - m.nets[a].pins.length)

  // 1. supplies: by name; the board's ground, whatever its name; VCC by the 5 V logic on it
  for (let n = 0; n < N; n++) { const v = railName(name(n)); if (v !== null) out.set(n, { v, kind: 'supply', why: v ? 'the supply\'s name' : 'ground', others: [] }) }
  if (bySize.length && power.has(bySize[0])) out.set(bySize[0], { v: 0, kind: 'supply', why: 'ground: the signal on the most pins', others: [] })
  for (const n of power) if (!out.has(n) && /^V(CC|DDA?)$/i.test(name(n))) {
    const u = m.nets[n].pins.filter(x => role(x) === 'supply' && (FIVE.test(x.part.val) || FIVE_KIND.test(d.chips!.on[x.part.ref]))).sort((a, b) => natural(a.part.ref, b.part.ref))[0]
    if (u) out.set(n, { v: 5, kind: 'supply', why: `it feeds 5 V chips, such as ${u.part.ref}${u.part.val ? ` (${u.part.val})` : ''}`, others: [] })
  }

  // 2. what a part does to a pin's signal: links to others, nothing, something unknown (bad), or a drive of its own
  const two = (p: PartM, x: PadM, ohm: number | null): Way => { const o = p.pads.find(q => q !== x)!; return o.net < 0 ? { bad: true } : { links: o.net === x.net ? [] : [{ to: o.net, ohm, part: p }] } }
  const way = (x: PadM): Way => {
    const p = x.part, k = seriesKind(p)
    const pins = new Set(p.pads.map(q => q.n)).size
    if (/^(E|ER|EMI|LF|FB|F)\d/i.test(p.ref) && pins === 3) {   // a three-pin filter: one pin on ground, the signal straight through the others
      const rest = p.pads.filter((q, i) => q.n !== x.n && p.pads.findIndex(y => y.n === q.n) === i), g = rest.filter(q => out.get(q.net)?.v === 0), o = rest.filter(q => !g.includes(q))
      return g.length === 1 && o.length === 1 && o[0].net >= 0 ? { links: o[0].net === x.net ? [] : [{ to: o[0].net, ohm: 0, part: p }] } : { bad: true }
    }
    if ((cap(p) && pins <= 2) || passive(p)) return null
    if (/^X(R|RP|RN|FB|E|ER|L|D|Q)\d/i.test(p.ref)) return { bad: true }   // a place that may be empty
    if (p.pads.length === 2 && (wire(p) || k === 'ferrite' || k === 'inductor')) return two(p, x, 0)
    if (p.pads.length === 2 && (isR(p.ref) || k === 'resistor' || /^ER\d|^E\d+R/i.test(p.ref))) return two(p, x, bead(p.val) ? 0 : ohms(p.val))
    if (k === 'pack') {
      const w = packs.wiring.get(p.ref), ohm = ohms(p.val)
      if (w === 'unfitted') return null
      if (w === 'bussed' && !packs.fileOrder) {
        const one = p.pads.find(q => q.n === '1'); if (!one || !out.has(one.net)) return { bad: true }
        return x === one ? { links: p.pads.filter(q => q !== one && q.net >= 0 && q.net !== one.net).map(q => ({ to: q.net, ohm, part: p })) } : { links: x.net === one.net ? [] : [{ to: one.net, ohm, part: p }] }
      }
      const pr = partners(p, packs); if (!pr || 'why' in pr) return { bad: true }
      const o = pr.pairs.get(x); return !o || o.net < 0 ? { bad: true } : { links: o.net === x.net ? [] : [{ to: o.net, ohm, part: p }] }
    }
    if (/^X?Q\d/i.test(p.ref)) return { bad: true }
    if (/^X?D\d/i.test(p.ref)) return { other: pinName(x), diode: p.pads.filter(q => q !== x) }
    if (/^(R|E|ER|EMI|LF|F|FU|RT|VR|Z)[A-Z]*\d/i.test(p.ref)) return { bad: true }
    const r = role(x)
    if (r === 'in' || r === 'nc') return null
    if (r === 'out') return { bad: true }   // always drives: what the resistors would do does not matter
    return { other: pinName(x), unsure: r ? r === 'unknown' || r === 'supply' || r === 'passive' || r === 'oe' : kindOf(p.ref) !== 1 }
  }

  // 3. a supply behind a bead, a coil or a few ohms is still that supply; joined so to two different ones, it is neither
  for (let again = true; again;) {
    again = false
    const add: [number, Volts][] = []
    for (let n = 0; n < N; n++) if (!out.has(n)) {
      const feeds = m.nets[n].pins.flatMap(x => {
        const w = way(x); let l = w && 'links' in w ? w.links : []
        if (!l.length && power.has(n) && x.part.pads.length === 2 && /^E\d/i.test(x.part.ref) && !x.part.val) l = x.part.pads.filter(q => q !== x && out.get(q.net)?.v === 0).map(q => ({ to: q.net, ohm: 0, part: x.part }))
        return l.filter(y => y.ohm !== null && y.ohm <= FEED && out.get(y.to)?.kind === 'supply')
      })
      if (!feeds.length || new Set(feeds.map(f => out.get(f.to)!.v)).size > 1) continue
      const f = feeds[0], v = out.get(f.to)!.v
      add.push([n, { v, kind: 'supply', why: `${name(f.to)} through ${[...new Set(feeds.map(y => y.part.ref))].slice(0, 3).join(' and ')}${f.ohm ? ` (${f.ohm} ohm, so a little less under load)` : ''}`, others: [] }])
    }
    for (const [n, v] of add) { out.set(n, v); again = true }
  }

  // 4. groups of signals joined by resistors, between supplies
  const seen = new Set<number>(d.no_volts ?? []), disputed = new Set((d.disputed ?? []).map(x => x[2]))
  for (let s = 0; s < N; s++) {
    if (seen.has(s) || out.has(s) || power.has(s) || !m.nets[s].pins.length) continue
    const group: number[] = [], links = new Map<number, Link[]>(), others: { at: number; pin: string }[] = []; let bad = !!d.no_volts?.includes(s), unsure = false; const diodes: PadM[] = []
    for (const todo = [s]; todo.length;) {
      const n = todo.pop()!; if (seen.has(n)) continue
      seen.add(n); group.push(n); const mine: Link[] = []; links.set(n, mine)
      if (disputed.has(d.nets[n]) || d.no_volts?.includes(n)) bad = true   // a pin that may or may not be on it
      for (const x of m.nets[n].pins) {
        const w = way(x); if (!w) continue
        if ('bad' in w) bad = true
        else if ('other' in w) { others.push({ at: n, pin: w.other }); unsure ||= !!w.unsure; diodes.push(...w.diode ?? []) }
        else for (const l of w.links) { mine.push(l); if (!out.has(l.to)) { if (power.has(l.to)) bad = true; else if (!seen.has(l.to)) todo.push(l.to) } }
      }
    }
    if (bad) continue
    const ends = [...new Set([...links.values()].flat().filter(l => out.has(l.to)).map(l => out.get(l.to)!.v))]
    if (!ends.length) continue
    // a pull to ground says nothing beside a pin that may be a source (an op amp's output, a reference); and a diode only
    // leaves the signal alone when its other end is on the very supply the resistors go to
    if (ends.length === 1 && ends[0] === 0 && unsure) continue
    if (diodes.some(q => ends.length > 1 || out.get(q.net)?.v !== ends[0])) continue
    const v = ends.length === 1 ? new Map(group.map(n => [n, ends[0]])) : solve(group, links, n => out.get(n)?.v)
    if (!v) continue
    // tied: the parts that go to the supply, wherever in the group they are, and the parts in series on the way to them
    const all = [...links.values()].flat(), pulls = new Set(all.filter(l => out.has(l.to))), sorted = (a: PartM[]) => [...new Set(a)].sort((x, y) => natural(x.ref, y.ref))
    for (const n of group) {
      const from = sorted((ends.length === 1 ? all.filter(l => pulls.has(l)) : all).map(l => l.part)), via = ends.length === 1 ? sorted(wayTo(n, links, l => pulls.has(l))) : []
      const rails = [...new Set([...links.values()].flat().filter(l => out.has(l.to) && out.get(l.to)!.kind === 'supply').map(l => name(l.to)))]
      const list = (a: string[]) => a.length > 4 ? `${a.slice(0, 4).join(', ')} and ${a.length - 4} more` : a.length > 1 ? `${a.slice(0, -1).join(', ')} and ${a.at(-1)}` : a[0]
      const o = others.sort((a, b) => +(b.at === n) - +(a.at === n) || kindOf(a.pin) - kindOf(b.pin) || natural(a.pin, b.pin)).map(x => x.pin)
      const parts = (a: PartM[]) => list(a.map(p => ohms(p.val) === null ? p.ref : `${p.ref} (${short(ohms(p.val)!)})`))
      out.set(n, { v: v.get(n)!, kind: o.length ? 'idle' : 'set', why: `${ends.length === 1 ? 'tied' : 'set'} by ${parts(from)} ${ends.length === 1 ? 'to' : 'between'} ${list(rails)}${via.length ? `, through ${parts(via)}` : ''}`, others: [...new Set(o)] })
    }
  }
  return out
}
/** The parts in series between a signal and the nearest signal of its group with a link that ends the way (one to a supply): none when it has one itself. */
function wayTo(from: number, links: Map<number, Link[]>, ends: (l: Link) => boolean): PartM[] {
  const by = new Map<number, PartM[]>([[from, []]])
  for (const todo = [from]; todo.length;) {
    const n = todo.shift()!, l = links.get(n) ?? []
    if (l.some(ends)) return by.get(n)!
    for (const x of l) if (links.has(x.to) && !by.has(x.to)) { by.set(x.to, [...by.get(n)!, x.part]); todo.push(x.to) }
  }
  return []
}
const short = (r: number) => r >= 1e6 ? `${+(r / 1e6).toPrecision(3)}M` : r >= 1e3 ? `${+(r / 1e3).toPrecision(3)}K` : `${r} ohm`

/** Ohm's law over the group: at each signal the currents through its resistors add up to nothing. Null when a value is missing. */
function solve(group: number[], links: Map<number, Link[]>, fixed: (n: number) => number | undefined): Map<number, number> | null {
  const root = new Map(group.map(n => [n, n])), find = (n: number): number => root.get(n) === n ? n : find(root.get(n)!)
  for (const [n, l] of links) for (const x of l) {
    if (x.ohm === null) return null
    if (x.ohm === 0) { if (fixed(x.to) !== undefined) return null; root.set(find(n), find(x.to)) }
  }
  const nodes = [...new Set(group.map(find))], at = new Map(nodes.map((n, i) => [n, i])), K = nodes.length
  if (K > 60) return null
  const A = nodes.map(() => new Array<number>(K + 1).fill(0))
  for (const [n, l] of links) for (const x of l) {
    if (!x.ohm) continue
    const i = at.get(find(n))!, f = fixed(x.to), g = 1 / x.ohm; if (f === undefined && find(x.to) === find(n)) continue
    A[i][i] += g; if (f !== undefined) A[i][K] += g * f; else A[i][at.get(find(x.to))!] -= g
  }
  for (let i = 0; i < K; i++) {
    let p = i; for (let r = i + 1; r < K; r++) if (Math.abs(A[r][i]) > Math.abs(A[p][i])) p = r
    if (Math.abs(A[p][i]) < 1e-12) return null;
    [A[i], A[p]] = [A[p], A[i]]
    for (let r = 0; r < K; r++) if (r !== i && A[r][i]) { const f = A[r][i] / A[i][i]; for (let c = i; c <= K; c++) A[r][c] -= f * A[i][c] }
  }
  return new Map(group.map(n => { const i = at.get(find(n))!; return [n, A[i][K] / A[i][i]] }))
}

const known = new WeakMap<Model, Map<number, Volts>>()
/** The voltage expected on a signal, or undefined where this board does not tell it. Worked out once per board. */
export function voltsOn(m: Model, n: number): Volts | undefined { let v = known.get(m); if (!v) known.set(m, v = voltages(m)); return v.get(n) }
/** In a few words: "2.5 V", or "5 V when nothing else drives it". */
export const voltShort = (v: Volts) => voltText(v.v) + (v.kind === 'idle' ? ' when nothing else drives it' : '')
/** Why, and for a signal others can drive, which pins those are. */
export const voltWhy = (v: Volts) => v.why + (v.others.length ? `. Can change it: ${v.others.slice(0, 6).join(', ')}${v.others.length > 6 ? ` and ${v.others.length - 6} more` : ''}` : '')
/** What the number is. */
export const VOLT_NOTE = 'DC against ground on a powered, working board. Worked out from this board\'s own parts and connections, not measured.'
/** "5 V", "2.5 V", "0.63 V", "-12 V". */
export const voltText = (v: number) => `${Math.abs(v) < 0.005 ? 0 : +v.toFixed(Math.abs(v) < 1 ? 2 : 1)} V`
