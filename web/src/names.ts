/** Human names beside tool-made net names, the schematic's suggestions for them, and friendly part names.
 *  Data from tools/export_data.py (boards/<id>/net_names.yaml, net_names.suggested.yaml, part_names.yaml); see HANDOFF.md.
 *  The original net name is always the key and always shown; a display name is only put in front of it. */
import type { BoardData, SheetSpot } from './types'

/** Names a tool made up (N$123, Net-(U8-Pad1)) rather than a signal name from the design. tools/net_names.py has the same rule. */
export const generated = (name: string) => /^(N\$|Net-\(|unconnected-)/.test(name)
/** What kind of part a reference names, for grouping: chips, connectors, the rest. tools/net_names.py kind() has the same rule. */
export const kindOf = (ref: string): 0 | 1 | 2 => /^(U|IC|Q|XU)\d/i.test(ref) ? 0 : /^(CN|J|P|JP|XCN|EDGE)\d/i.test(ref) ? 1 : 2

// ---- Friendly names: off by default, remembered in localStorage (never in links)
const KEY = 'abv-friendly'
let friendly = (() => { try { return localStorage.getItem(KEY) === '1' } catch { return false } })()
export const friendlyOn = () => friendly
export function setFriendly(on: boolean) { friendly = on; try { localStorage.setItem(KEY, on ? '1' : '0') } catch { /* not kept */ } }

type Index = { nets: Map<number, [string, string]>; sugg: Map<number, [string, number, number, number]>; parts: Map<string, string>; from: unknown[] }
const cache = new WeakMap<BoardData, Index>()
function index(d: BoardData) {
  let c = cache.get(d)
  const from = [d.net_names, d.suggest, d.part_names, d.pinouts]   // built again if any of these is replaced
  if (!c || c.from.some((x, i) => x !== from[i])) {
    const parts = new Map<string, string>()
    for (const p of d.pinouts?.ports ?? []) if (p.name && kindOf(p.ref) < 2) parts.set(p.ref, p.name)   // a port's name, from the pinouts
    for (const [r, n] of d.part_names ?? []) if (kindOf(r) < 2) parts.set(r, n)                          // part_names.yaml, with a source
    c = { nets: new Map((d.net_names ?? []).map(([i, n, s]) => [i, [n, s]])), sugg: new Map((d.suggest ?? []).map(([i, n, p, x, y]) => [i, [n, p, x, y]])), parts, from }
    cache.set(d, c)
  }
  return c
}
/** A chip's or connector's friendly name, whether or not the toggle is on; null for passives and unnamed parts. */
export const partName = (d: BoardData, ref: string) => index(d).parts.get(ref) ?? null
/** A reference as shown: its friendly name with Friendly names on, else the reference. Passives always keep theirs. */
export const refText = (d: BoardData, ref: string) => (friendly && partName(d, ref)) || ref
/** A part's reference, and with Friendly names on its friendly name before it: "Odd CIA (U300)". For headings and lists. */
export const refBoth = (d: BoardData, ref: string) => { const f = friendly && partName(d, ref); return f ? `${f} (${ref})` : ref }

const ENDS = /^(.*\S) \((\S+) - (\S+)\)$/
/** A net's display name, with the parts at its ends as friendly names when that is on; null when it has none. */
export function displayName(d: BoardData, n: number): string | null {
  const e = n >= 0 ? index(d).nets.get(n) : undefined; if (!e) return null
  const m = ENDS.exec(e[0]); return m ? `${m[1]} (${refText(d, m[2])} - ${refText(d, m[3])})` : e[0]
}
/** Where a net's display name comes from (its src), or null. */
export const nameSource = (d: BoardData, n: number) => index(d).nets.get(n)?.[1] ?? null
/** A net as one line of text: "_ACK (U7 - D572) · Net-(D572-1)", the original after the display name; else the original. */
export function netText(d: BoardData, n: number): string {
  if (n < 0) return 'no known connection'
  const x = displayName(d, n); return x ? `${x} · ${d.nets[n]}` : d.nets[n]
}
/** Everything a search for a net may match: the original, the display name, and that with the references the ends name. */
export function netSearch(d: BoardData, n: number): string {
  const e = index(d).nets.get(n); if (!e) return d.nets[n]
  const m = ENDS.exec(e[0]), f = m ? [m[2], m[3]].map(r => partName(d, r) ?? '').join(' ') : ''
  return `${d.nets[n]} ${e[0]} ${f}`
}
// ---- Unnamed nets: named by the part pins they join, from the board's own pads only
type PinAt = [ref: string, pin: string]
const byNet = new WeakMap<BoardData, { parts: BoardData['parts']; pins: Map<number, PinAt[]> }>()
const nat = (a: string, b: string) => a.localeCompare(b, undefined, { numeric: true })
/** Every part pin on a net, chips first, then connectors, then the rest; by reference and pin in natural order. */
function netPins(d: BoardData, n: number): PinAt[] {
  let c = byNet.get(d)
  if (!c || c.parts !== d.parts) {
    const pins = new Map<number, PinAt[]>()
    for (const p of d.parts) for (const q of p[3]) if (q[8] >= 0) { const a = pins.get(q[8]); if (a) a.push([p[0], q[0]]); else pins.set(q[8], [[p[0], q[0]]]) }
    for (const a of pins.values()) a.sort((x, y) => kindOf(x[0]) - kindOf(y[0]) || nat(x[0], y[0]) || nat(x[1], y[1]))
    c = { parts: d.parts, pins }; byNet.set(d, c)
  }
  return c.pins.get(n) ?? []
}
/** "R12 pin 2, U5 pin 14 +3 more": the part pins a net joins, leaving out the one it is seen from. Only the board's data. */
export function joinsText(d: BoardData, n: number, except?: { ref: string; pin: string }, max = 3): string {
  const w = d.pin_names === 'file-order' ? 'pad' : 'pin'
  const o = netPins(d, n).filter(([r, p]) => !(except && r === except.ref && p === except.pin))
  if (!o.length) return except ? `only this ${w}` : `no ${w}s`
  return o.slice(0, max).map(([r, p]) => `${refText(d, r)} ${w} ${p}`).join(', ') + (o.length > max ? ` +${o.length - max} more` : '')
}
/** A tool-named net with no display name, without a name to show. */
const unnamed = (d: BoardData, n: number) => n >= 0 && generated(d.nets[n]) && !displayName(d, n)
/** A net as one line where nothing beside it says where it goes: a tool-named net with no display name reads
 *  "unnamed net: R12 pin 2, U5 pin 14 +3 more · N$652"; any other net as netText. */
export function netLong(d: BoardData, n: number, except?: { ref: string; pin: string }): string {
  return unnamed(d, n) ? `unnamed net: ${joinsText(d, n, except)} · ${d.nets[n]}` : netText(d, n)
}

/** A net as a node: the display name, then the original in grey and small. A tool-made name alone reads "unnamed net",
 *  greyed, with the part pins it joins (left out with short, where the row already shows them) and the original small.
 *  The caller gives the element maker so this stays free of the panel. */
export function netNode(d: BoardData, n: number, el: (t: 'span', c?: string, x?: string) => HTMLElement,
  o: { short?: boolean; except?: { ref: string; pin: string } } = {}): HTMLElement | Text {
  if (n < 0) return el('span', 'sd', 'no known connection')
  const x = displayName(d, n), name = d.nets[n]
  if (x) { const s = el('span', 'dname'); s.title = 'Name from ' + nameSource(d, n); s.append(x, ' ', el('span', 'orig', name)); return s }
  if (!generated(name)) return document.createTextNode(name)
  const s = el('span', 'sd unnamed', o.short ? 'unnamed net' : 'unnamed net: ' + joinsText(d, n, o.except)); s.append(' ', el('span', 'orig', name))
  s.title = 'This net has no name in the board\'s data, only ' + name + ' made by a tool'; return s
}

/** What the schematic suggests for a tool-named net that has no display name yet: the sentence, and the spot on the sheet.
 *  Never shown as the name. */
export function suggestion(d: BoardData, n: number): { name: string; text: string; at: SheetSpot } | null {
  if (n < 0 || !generated(d.nets[n]) || index(d).nets.has(n)) return null
  const s = index(d).sugg.get(n); if (!s) return null
  const [name, page, x, y] = s, pg = `(page ${page + 1})`
  return { name, at: [page, x, y], text: d.suggest_same_revision ? `The schematic suggests ${name} ${pg}; not confirmed.` : `The schematic, for another revision, suggests ${name} ${pg}; not confirmed.` }
}

export const ISSUES = 'https://github.com/stefanskotte/amiga-board-view/issues/new'
const MAX_URL = 6000
/** A link to the "Name" issue form (.github/ISSUE_TEMPLATE/name.yml) with board, current name and a note filled in,
 *  and the suggested name when there is one, so the person only types (or confirms) the name and presses Submit.
 *  Only the URL's query: no API, nothing is sent by the viewer. Kept under about 6 kB. */
export const nameFormUrl = (boardName: string, boardId: string, current: string, suggested: string, note: string) =>
  formUrl({ template: 'name.yml', title: `Name: ${boardName} ${current}`, board: `${boardName} (${boardId})`, net: current, name: suggested }, note)
function formUrl(fields: Record<string, string>, note: string): string {
  const q = (n: string) => new URLSearchParams({ ...fields, note: n }).toString()
  let n = note, u = q(n)
  while (u.length > MAX_URL && n.length > 40) { n = n.slice(0, Math.floor(n.length * 0.8)) + ' …'; u = q(n) }
  return ISSUES + '?' + u
}
/** "Suggest a name" for a tool-named net: up to 20 of its pins in the note, the schematic's suggestion as the name. */
export function suggestUrl(d: BoardData, board: string, n: number, pins: string[]): string {
  const s = suggestion(d, n)
  const note = `Pins (${pins.length}): ${pins.slice(0, 20).join(', ')}${pins.length > 20 ? ` and ${pins.length - 20} more` : ''}` +
    (s ? `\nThe schematic suggests ${s.name} (page ${s.at[0] + 1}).` : '')
  return nameFormUrl(board, d.id, d.nets[n], s?.name ?? '', note)
}
/** "Suggest a part number" for a chip or transistor with no value: the part number form (part.yml), its pin count in the note. */
export const partNumberUrl = (d: BoardData, board: string, ref: string, note: string) =>
  formUrl({ template: 'part.yml', title: `Part number: ${board} ${ref}`, board: `${board} (${d.id})`, part: ref }, note)
/** "Suggest a friendly name" for a chip or connector: its value in the note. */
export const partUrl = (d: BoardData, board: string, ref: string, value: string) =>
  nameFormUrl(board, d.id, ref, '', value ? `Value: ${value}` : '')
