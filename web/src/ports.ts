/** Port pinouts: the face drawing and the pin list for a connector that pinouts/*.yaml describes. */
import { el, link, sameName } from './panel'
import { generated } from './names'
import type { Connector, PinStatus, Pinouts, PortPin, Port } from './types'

export type PortView = 'face' | 'back'
export interface Spot { n: string; x: number; y: number }

/** Where each pin sits, in pin pitches, as seen from `view`. D-sub: the standard numbering, wide row on top
 *  (male face: pin 1 top left; a female socket's face mirrors it; from behind mirrors the face). Pads: the board's own pad
 *  positions seen from above, mirrored from below. Table-only connectors have no drawing. */
export function faceLayout(c: Connector, pads: { n: string; x: number; y: number }[] | null, view: PortView, pins?: string[]): Spot[] | null {
  if (c.type === 'dsub') {
    const top = Math.ceil(c.pins / 2), out: Spot[] = []
    for (let i = 1; i <= c.pins; i++) out.push(i <= top ? { n: String(i), x: i - 1, y: 0 } : { n: String(i), x: i - top - 0.5, y: 1 })
    const mirror = (c.gender === 'female') !== (view === 'back')
    return mirror ? out.map(p => ({ ...p, x: top - 1 - p.x })) : out
  }
  if (c.type === 'pads' && pads) {
    const want = pins && new Set(pins), seen = new Set<string>()   // only the port's own pins: shell and mounting pads neither drawn nor counted
    const ps = pads.filter(p => /^[1-9]\d*$/.test(p.n) && (!want || want.has(p.n)) && !seen.has(p.n) && !!seen.add(p.n))
    if (!ps.length) return null
    const xs = ps.map(p => p.x), ys = ps.map(p => p.y), x0 = Math.min(...xs), y0 = Math.min(...ys), x1 = Math.max(...xs)
    const steps = [...xs.map(x => x - x0), ...ys.map(y => y - y0)].filter(d => d > 20)
    const pitch = steps.length ? Math.min(...steps) : 1, r = (v: number) => Math.round(v / pitch * 2) / 2
    return ps.map(p => ({ n: p.n, x: r(view === 'back' ? x1 - p.x : p.x - x0), y: r(p.y - y0) }))
  }
  return null
}

export function viewLabel(c: Connector, view: PortView): string {
  if (c.type === 'dsub') return view === 'face'
    ? (c.gender === 'male' ? 'Looking into the port on the machine, wide row on top' : 'Looking into the socket on the machine, wide row on top')
    : (c.gender === 'male' ? 'From behind the port (solder side), wide row on top' : 'From behind the socket (solder side), wide row on top')
  return view === 'face' ? 'Seen from above the board (parts side)' : 'Seen from below the board (solder side)'
}

/** A net's own name without the schematic sheet path: '/Paula & Audio Stuff/up1' -> 'up1'. */
export const netName = (n: string) => n.replace(/^.*\/(?=[^/]+$)/, '')

/** A tool-made net name (Net-(...), N$123, unconnected-...) says nothing to a repairer. */
export const unnamedNet = (full: string) => generated(netName(full))
/** A board net as a port pin shows it: its own name, or for an unnamed net the part pins it reaches, from the board's
 *  data ("unnamed net (R12 pin 2, U5 pin 14 +3 more)"). */
export function boardNet(full: string, joins?: string): string {
  return unnamedNet(full) ? (joins ? `unnamed net (${joins})` : 'unnamed net') : netName(full)
}
/** What the board has at a port pin. joins: for an unnamed net, the part pins it reaches ("R12 pin 2, U5 pin 14"). */
export function statusText(st: PinStatus, full: string | null, joins?: string): string {
  const net = full == null ? null : boardNet(full, joins)
  switch (st) {
    case 'agree': case 'unknown': return net ? 'board: ' + net : 'board: no connection'
    case 'noname': return 'board: ' + (full == null ? 'unnamed net' : net)
    case 'differ': return 'board: ' + net + ', differs'
    case 'open': return 'board: no connection'
    case 'nopad': return 'board: no such pin'
    case 'nc': return 'not connected'
    case 'disputed': return 'board: unsure (netlist and copper disagree)'
  }
}
/** The name the board's own schematic prints at a pin, where it is not the pin's name already (compared as pinouts.norm does). */
export function sheetName(signal: string | null, sheet: string | null | undefined): string | null {
  return sheet && !(signal && sameName(signal, sheet)) ? 'sheet: ' + sheet : null
}
/** Which schematic page the port's pin names come from, or that it prints only numbers there. */
export function sheetLine(port: Port): string | null {
  const s = port.sheet; if (!s) return null
  const which = `${s.title} schematic${s.same_revision ? '' : ' (another revision)'}, page ${s.page}`
  return port.pins.some(p => p[8]) ? `Pin names from the ${which}.` : `The ${which}, prints pin numbers only here.`
}
const mark: Record<PinStatus, string> = { agree: 'ok', noname: '', differ: 'bad', open: 'bad', nopad: 'bad', nc: 'nc', unknown: 'unk', disputed: 'unk' }
const short = (s: string | null) => s == null ? '?' : s === 'NC' ? '' : s.replace(/^_/, '').replace(/\*$/, '').slice(0, 7)
const describe = (c: Connector) => c.type === 'dsub' ? `D-sub, ${c.pins} pins, ${c.gender} on the machine` : c.type === 'pads' ? 'Board header' : 'Socket'

export interface PortActions { pin(n: string): void; view(v: PortView): void
  /** For an unnamed net at this pin: the part pins it reaches, from the board's data ("R12 pin 2, U5 pin 14 +3 more"). */
  joins?(n: string): string | null }

/** The port's section in the part view: name, orientation switch and label, drawing, pins, differences, sources. */
export function renderPort(port: Port, all: Pinouts, pads: { n: string; x: number; y: number }[], view: PortView, cur: string | null, act: PortActions): HTMLElement {
  const box = el('section', 'port')
  box.append(el('h2', '', 'Port: ' + port.name), el('p', 'm', describe(port.connector) + (port.checked ? '. Checked against: ' + port.checked + '.' : '.')))
  const sl = sheetLine(port); if (sl) box.append(el('p', 'm', sl))
  const spots = faceLayout(port.connector, pads, view, port.pins.map(p => p[0])), pins = new Map(port.pins.map(p => [p[0], p]))
  if (spots) {
    const sw = el('div', 'seg pv join')
    for (const [v, t] of [['face', port.connector.type === 'dsub' ? 'Looking in' : 'From above'], ['back', port.connector.type === 'dsub' ? 'From behind' : 'From below']] as const) {
      const b = el('button', 'btn btn-xs join-item', t); b.setAttribute('aria-pressed', String(v === view)); b.onclick = () => act.view(v); sw.append(b)
    }
    const wrap = el('div', 'facew'); wrap.append(drawing(port, spots, pins, cur, act))   // wide headers scroll sideways rather than shrink
    box.append(sw, el('p', 'pvl', viewLabel(port.connector, view)), wrap)
  } else if (port.connector.type === 'table') box.append(el('p', 'm', 'Not drawn: ' + port.connector.why + '.'))
  const t = el('div', 'pins')
  for (const p of port.pins) {
    const [n, sig, desc, why, , net, st, note] = p
    const r = el('button', 'r pr ' + mark[st]); r.dataset.n = n
    if (n === cur) { r.classList.add('cur'); r.setAttribute('aria-current', 'true') }
    const a = el('span'); a.append(el('b', '', n + ' '), sig == null ? el('i', '', 'not confirmed') : sig === 'NC' ? el('i', '', 'not connected') : sig)
    if (desc) a.append(el('span', 'sd', ' ' + desc))
    const sn = sheetName(sig, p[8]); if (sn) a.append(el('span', 'sd', ' (' + sn + ')'))
    const joins = net && unnamedNet(net) ? act.joins?.(n) ?? undefined : undefined
    const b = el('span', '', sig == null ? (why ?? '') : statusText(st, net, joins))
    if (sig == null && net) b.append(el('span', 'sd', ' (board: ' + boardNet(net, joins) + ')'))
    r.append(a, b); r.title = [net && 'Board net: ' + net, note].filter(Boolean).join('\n')
    r.onclick = () => act.pin(n); t.append(r)
  }
  box.append(t)
  const diffs = port.pins.filter(p => p[7])
  if (diffs.length) {
    box.append(el('h3', '', 'Where the board differs (' + diffs.length + ')'))
    const ul = el('ul', 'diffs'); for (const p of diffs) ul.append(el('li', '', 'Pin ' + p[0] + ': ' + p[7])); box.append(ul)
  }
  if (port.note) box.append(el('p', 'm', port.note))
  const used = [...new Set(port.pins.flatMap(p => p[4]))], src = el('p', 'm srcs', 'Sources: ')
  used.forEach((k, i) => { const s = all.sources[k]; if (i) src.append('; '); src.append(s ? link(s.cite, s.url) : k) })
  box.append(src)
  return box
}

const NS = 'http://www.w3.org/2000/svg'
const svg = <K extends keyof SVGElementTagNameMap>(t: K, a: Record<string, string | number>) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, String(a[k])); return e }

function drawing(port: Port, spots: Spot[], pins: Map<string, PortPin>, cur: string | null, act: PortActions): SVGSVGElement {
  const P = spots.length <= 15 ? 46 : 34, pad = 30, w = Math.max(...spots.map(s => s.x)) * P + 2 * pad, h = Math.max(...spots.map(s => s.y)) * P + 2 * pad + 12
  const s = svg('svg', { viewBox: `0 0 ${w} ${h}`, class: 'face', role: 'group', 'aria-label': port.name + ' pin layout', style: `min-width:${Math.round(w * 0.72)}px` })
  if (port.connector.type === 'dsub') {   // the D-shaped shell: wider at the top row
    const k = 6, x0 = pad - 16, x1 = w - pad + 16, y1 = h - 8
    s.append(svg('path', { d: `M${x0} ${k} H${x1} L${x1 - 18} ${y1} H${x0 + 18} Z`, class: 'shell' }))
  }
  const female = port.connector.type === 'dsub' && port.connector.gender === 'female'
  for (const sp of spots) {
    const p = pins.get(sp.n), st = p ? p[6] : 'nc', cx = pad + sp.x * P, cy = pad + sp.y * P
    const g = svg('g', { class: 'pin ' + mark[st] + (sp.n === cur ? ' cur' : ''), tabindex: 0, role: 'button', 'aria-label': `Pin ${sp.n}: ${p?.[1] ?? 'not confirmed'}` })
    g.append(svg('circle', { cx, cy, r: 11, class: female ? 'hole' : 'pinc' }))
    const num = svg('text', { x: cx, y: cy + 4, 'text-anchor': 'middle', class: 'pn' }); num.textContent = sp.n
    const lab = svg('text', { x: cx, y: cy + (sp.y === 0 && spots.some(q => q.y > 0) ? -14 : 24), 'text-anchor': 'middle', class: 'ps' }); lab.textContent = short(p?.[1] ?? null)
    const tip = svg('title', {}); tip.textContent = `Pin ${sp.n}: ${p?.[1] ?? 'not confirmed'}${p?.[2] ? ' (' + p[2] + ')' : ''}${p && sheetName(p[1], p[8]) ? ', ' + sheetName(p[1], p[8]) : ''}`
    g.append(num, lab, tip)
    g.addEventListener('click', () => act.pin(sp.n))
    g.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); act.pin(sp.n) } })
    s.append(g)
  }
  return s
}
