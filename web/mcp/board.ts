/** Board lookup for the MCP server: which board, which pin or signal a question means, and what the data says about it.
 *  Pure: no network, no files. Nothing is picked silently: an unclear name is refused with the candidates. */
import { buildModel, COPPER_ONLY, FILE_ORDER, type Model, type PadM, type PartM } from '../src/model'
import { displayName, generated, joinsText, kindOf, partName, suggestion } from '../src/names'
import { natural, search } from '../src/search'
import type { BoardData, BoardMeta, Pinouts } from '../src/types'
import { seriesKind } from '../src/through'
import { voltShort, voltsOn, voltWhy } from '../src/volts'
import { formatHash, type LinkState } from '../src/url'

export const SITE = 'https://amigainfo.com/'
/** A question the data cannot answer as asked. Its message goes to the agent, so it says what to ask instead. */
export class AskError extends Error {}

/** A board without its geometry, as tools/build.py writes it: pads are [pin, layer, net]. */
export type SlimBoard = Omit<BoardData, 'parts' | 'tracks' | 'vias' | 'polys' | 'outline'> & {
  parts: [string, string, 0 | 1, [string, 0 | 1 | 2, number][]][]
  /** The schematic sheets (1-based) each reference is printed on. */
  sheets?: Sheets }
export interface Sheets { title: string; same_revision: boolean; on: Record<string, number[]>; pages?: number }
export const fromSlim = (s: SlimBoard): Model => buildModel({ ...s, tracks: [], vias: [], polys: [], outline: [],
  parts: s.parts.map(([r, v, side, pads]) => [r, v, side, pads.map(([n, L, net]) => [n, 0, 0, 1, 1, 0, 0, L, net]), []]) })

const flat = (s: string) => s.toLowerCase().replace(/[^a-z0-9+]/g, '')
export function resolveBoard(index: BoardMeta[], q: string): BoardMeta {
  const exact = index.find(b => b.id === q.trim()) ?? index.find(b => flat(b.name) === flat(q))
  if (exact) return exact
  const words = q.toLowerCase().split(/[^a-z0-9+.]+/).filter(w => w && w !== 'amiga' && w !== 'commodore')
  // word by word from its start, so that the 5 of "Rev 5" is not found in A500, nor the 1 of "Rev 1" in 1.7's 17
  const fits = (b: BoardMeta, w: string) => `${b.id} ${b.name}`.toLowerCase().split(/[^a-z0-9+.]+/).some(t => t.startsWith(w) && !(/\d$/.test(w) && /^\d/.test(t.slice(w.length))))
  const asked = words.filter(w => w !== 'rev' && w !== 'revision'), hits = asked.length ? index.filter(b => asked.every(w => fits(b, w))) : []
  if (hits.length === 1) return hits[0]
  const list = (bs: BoardMeta[]) => bs.map(b => `${b.id} (${b.name})`).join(', ')
  const model = asked.filter(w => /[a-z]/.test(w) && /\d/.test(w)), near = hits.length || !model.length ? [] : index.filter(b => model.every(w => fits(b, w)))
  if (near.length) throw new AskError(`There is no "${q}" here. Of that model there is: ${list(near)}. Another revision differs in parts and connections: ask before using one as a guide, and say that you did.`)
  throw new AskError(hits.length ? `"${q}" could be any of these boards; ask which revision it is, then use its id: ${list(hits)}`
    : `No board here matches "${q}". Boards: ${list(index)}`)
}

/** What every answer says about its board: where the data is from and what it cannot tell. */
export function boardHead(b: BoardMeta, m?: Model) {
  const limits = m ? [...m.data.disputed?.length ? [`${m.data.disputed.length} pins of this board are disputed: its netlist and its copper disagree, so they are on no signal here and a list or trace can lack them.`] : [], ...m.data.copper_only ? [COPPER_ONLY] : [], ...m.data.pin_names ? [FILE_ORDER] : []] : []
  return { id: b.id, name: b.name, kind: b.kind, source: b.credit, source_url: b.source_url, licence: b.licence, note: b.note, limits, url: link(b.id) }
}
/** The schematic sheets with a part, each a link that opens the board and the sheet side by side. */
export function sheetsOf(m: Model, board: string, ref: string) {
  const s = (m.data as { sheets?: Sheets }).sheets, on = s?.on[ref]
  return on?.length ? { schematic: { title: s!.title, same_revision: s!.same_revision, ...s!.same_revision ? {} : { note: 'This schematic is for another revision than the board: use it as a guide.' }, sheets: on.map(sheet => ({ sheet, url: link(board, { part: ref, sheet }) })) } } : {}
}
export const link = (board: string, s: LinkState = {}) => SITE + formatHash({ board, ...s })

/** A supply or ground, by the board's own list or by its name (+VOUT, -5V, AGND): a trace never runs along one. */
const RAIL = /^(\+|-\d|-AV(ID)?$|_?([ADS]?GND|GROUND|VCC|VDD|VSS|VEE)([ _].*)?$)/i
export const isRail = (m: Model, n: number) => n >= 0 && (!!m.data.power?.includes(n) || !!m.data.plane_nets?.includes(n) || RAIL.test(m.data.nets[n]) || RAIL.test(displayName(m.data, n) ?? ''))

export interface Signal { name: string; id: string; named: boolean; pins: number; supply: boolean; note?: string
  /** Pins the netlist puts on this signal where the copper disagrees: on no signal in the data. */
  disputed_pins?: number
  /** DC against ground on a working board, as far as its own parts tell it (src/volts.ts), and why. */
  expected_voltage?: string }
export const disputedOn = (m: Model, n: number) => (m.data.disputed ?? []).filter(x => x[2] === m.data.nets[n]).map(x => `${x[0]}.${x[1]}`)
export function signalOf(m: Model, n: number): Signal {
  const id = m.data.nets[n], x = displayName(m.data, n), s = suggestion(m.data, n), v = voltsOn(m, n)
  return { name: x ?? id, id, named: !!x || !generated(id), pins: m.nets[n].pins.length, supply: isRail(m, n), ...disputedOn(m, n).length ? { disputed_pins: disputedOn(m, n).length } : {}, ...s ? { note: s.text } : {}, ...v ? { expected_voltage: `${voltShort(v)} (${voltWhy(v)})` } : {} }
}

export interface PinInfo { part: string; pin: string; status: 'known' | 'unknown' | 'disputed'; signal: Signal | null; joins?: string; why?: string }
export function pinInfo(m: Model, d: PadM): PinInfo {
  const at = { part: d.part.ref, pin: d.n }
  if (d.net >= 0) return { ...at, status: 'known', signal: signalOf(m, d.net), joins: joinsText(m.data, d.net, { ref: d.part.ref, pin: d.n }, 6) }
  const x = m.data.disputed?.find(q => q[0] === d.part.ref && q[1] === d.n)
  if (!x) return { ...at, status: 'unknown', signal: null, why: 'The data gives this pin no signal. That is not proof that it is unconnected: measure it.' }
  const copper = (x[4] ?? []).filter(j => j[0] !== x[2]).map(j => `${j[0] || 'unnamed'} (${j[2].slice(0, 4).join(', ')})`).join('; ')
  return { ...at, status: 'disputed', signal: null, why: `The netlist says ${x[2]}, but the traced copper does not agree${copper ? `: it also reaches ${copper}` : ''}. Treat it as unknown and measure it.` }
}

export function findPart(m: Model, ref: string): PartM {
  const t = ref.trim().toLowerCase(), p = m.parts.find(o => o.ref.toLowerCase() === t)
  if (p) return p
  const near = search(m, ref.trim()).parts.slice(0, 8).map(o => partLine(m, o))
  throw new AskError(`This board has no part "${ref}".${near.length ? ` Close: ${near.join(', ')}` : ' Try search_board.'}`)
}
export const partLine = (m: Model, o: PartM) => { const x = [partName(m.data, o.ref), o.val].filter(Boolean).join(', '); return x ? `${o.ref} (${x})` : o.ref }

/** A signal name with the marks for "active low" left off, so /STERM, STERM* and _STERM are one question. */
const bare = (s: string) => s.trim().toLowerCase().replace(/^[/_~#!]+|[*#]+$/g, '')
const base = (s: string) => s.replace(/ \(\S+ - \S+\)$/, '')
export function resolveSignal(m: Model, q: string): number {
  const names = m.data.nets.map((id, n) => [id, displayName(m.data, n) ?? id]), t = q.trim().toLowerCase()
  for (const same of [(s: string) => s.toLowerCase() === t, (s: string) => base(s).toLowerCase() === t, (s: string) => bare(base(s)) === bare(q)]) {
    const hits = names.flatMap(([a, b], n) => same(a) || same(b) ? [n] : [])
    if (hits.length === 1) return hits[0]
    if (hits.length) throw new AskError(`"${q}" names ${hits.length} separate signals on this board: ${hits.slice(0, 12).map(n => names[n][1] === names[n][0] ? names[n][0] : `${names[n][1]} [${names[n][0]}]`).join(', ')}. Use one of these names.`)
  }
  const near = search(m, bare(q)).signals.slice(0, 10).map(([, n]) => names[n][1])
  throw new AskError(`This board has no signal "${q}".${near.length ? ` Close: ${near.join(', ')}` : ''} Many signals have no name in the data: start from a pin instead, like U12.21.`)
}

/** Where a trace starts: a pin, or a whole signal. */
export interface Point { label: string; net: number; pad: PadM | null }
export function resolvePoint(m: Model, q: string): Point {
  const g = /^\s*(.+?)(?:\s*[.:]\s*|\s+)(?:(?:pin|pad)\s*)?([\w+-]+)\s*$/i.exec(q), t = g?.[1].toLowerCase()
  const part = g && m.parts.find(o => o.ref.toLowerCase() === t)
  if (part) {
    const pads = part.pads.filter(d => d.n.toLowerCase() === g[2].toLowerCase())
    if (!pads.length) throw new AskError(`${part.ref} has no ${m.pin} ${g[2]}. It has: ${part.pads.map(d => d.n).sort(natural).slice(0, 60).join(', ')}`)
    const nets = [...new Set(pads.map(d => d.net))]
    if (nets.length > 1) throw new AskError(`${part.ref} has ${pads.length} pads numbered ${g[2]} on different signals: ${nets.map(n => n < 0 ? 'unknown' : signalOf(m, n).name).join(', ')}. Name the signal instead.`)
    return { label: `${part.ref}.${pads[0].n}`, net: nets[0], pad: pads[0] }
  }
  if (m.parts.some(o => o.ref.toLowerCase() === q.trim().toLowerCase())) throw new AskError(`"${q}" is a part; name one of its pins, like ${q.trim()}.${findPart(m, q).pads[0]?.n ?? 1}`)
  const net = resolveSignal(m, q)
  return { label: signalOf(m, net).name, net, pad: null }
}

export const portOf = (m: Model, ref: string): Pinouts['ports'][number] | undefined => m.data.pinouts?.ports.find(p => p.ref === ref)
/** Where a trace ends: chips, hybrids and connectors, by their letters, or by a dozen pins on a part that is no resistor pack. */
export const chips = (o: PartM) => !/^(Q|JP|XJP|SW)\d/i.test(o.ref) && (kindOf(o.ref) < 2 || /^(HY\d|U-)/i.test(o.ref) || (o.pads.length >= 12 && seriesKind(o) !== 'pack'))
