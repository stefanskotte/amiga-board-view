import { FILE_ORDER, pinCount, pinLabel, pinsTitle, powerWords, type Model, type PadM, type PartM } from './model'
import type { PairView, Selected } from './render'
import { natural, search } from './search'
import type { Pair, Star } from './star'
import type { Through } from './through'
import { isBead, shared } from './through'
import type { BoardData, BoardMeta, Dispute, SheetSpot } from './types'
import type { Status } from './notes'
import { STATUS } from './status'
import { VOLT_NOTE, voltShort, voltsOn, voltWhy } from './volts'
import { displayName, generated, joinsText, kindOf, netLong, netNode, netText, partName, partNumberUrl, partUrl, refBoth, refText, suggestion, suggestUrl, friendlyOn } from './names'
export { generated, kindOf }

export interface PanelActions {
  go(o: PartM, d?: PadM): void; openPart(o: PartM): void; toggle(n: number): void; pin(o: PartM, d: PadM): void; back(): void
  starLines(on: boolean): void; starPower(on: boolean): void; allPins(): void; hot(o: PartM | null): void
  close(): void; allRows(): void
  /** Is there a note on this part (or this pin of it)? */
  /** Whether a part or pin has a note, and its status if it has one. */
  noted?(ref: string, pin?: string): boolean | Status
  /** Write or edit the note on a pin. */
  notePin?(o: PartM, d: PadM): void
  /** Where a signal is on the schematic, if one is linked. */
  sheets?(n: number): Node | null
  /** Show this chosen signal's pins in the list. */
  openSignal?(n: number): void
  /** A handler that opens the schematic at this spot, or null where the schematic cannot be shown (the offline file). */
  sheetAt?(at: SheetSpot): (() => void) | null
  /** Show only the connections between the open part and this one; null goes back to all of the open part's. */
  pair?(o: PartM | null): void
  /** Show the whole board, hide the other parts, or show only the two parts and the copper between them. */
  pairView?(v: PairView): void
  /** The board's name, for the "Suggest a name" issue. */
  boardName?(): string
  /** Turn following through series parts on or off, and how many parts deep. */
  through?(on: boolean, depth: number): void
}
/** What the signal list shows of following through series parts: the switch, the hops, and the result for the open signal
 *  (null when it is off, or the open signal is power or ground: power). */
export interface ThroughPanel { on: boolean; depth: number; t: Through | null; power: boolean }
/** What the part view shows of the star: the result, and the switches that made it. */
export interface StarPanel { s: Star; on: boolean; withPower: boolean; pin: PadM | null; prev: string | null; allRows: boolean
  /** A pair's signals and the colours the board draws them in. */
  colours?: Map<number, string>
  /** What the board shows of a pair (render.ts PairDraw). */
  view?: PairView }
const STAR_ROWS = 12

export const el = <K extends keyof HTMLElementTagNameMap>(t: K, c = '', x?: string) => {
  const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e
}
const grey = (n: Node) => { const s = el('span', 'sd'); s.append(n); return s }
const swatch = (c: string) => { const w = el('span', 'sw'); w.style.background = c; return w }
const row = (a: string | (string | Node)[], b: string | Node, f: () => void) => {
  const r = el('button', 'r'), l = el('span')
  typeof a === 'string' ? l.append(a) : l.append(...a)
  const v = el('span'); v.append(b); r.append(l, v); r.onclick = f; return r
}
export const link = (text: string, href: string) => { const a = el('a', '', text); a.href = href; a.target = '_blank'; a.rel = 'noopener'; return a }
export const sideOf = (d: PadM) => d.L === 2 ? 'through-hole' : d.L ? 'bottom' : 'top'
export const NO_VALUE = 'no value in the source data'
export const NO_VALUE_WHY = "The source data for this board gives no value for this part. Check the marking on the part or the schematic."
/** A part's value for a list, or "no value in the source data", greyed, with why on hover. Never a guess. */
export function valueLabel(v: string): Node {
  const t = cleanValue(v); if (t) return document.createTextNode(t)
  const s = el('span', 'sd novalue', NO_VALUE); s.title = NO_VALUE_WHY; return s
}
/** A part's value as plain text (tips, spoken text): the value, or "no value in the source data" when there is none or it is blank. */
export const valueText = (v: string) => cleanValue(v) || NO_VALUE
/** The open signal: the one asked for while it is still chosen, else the most recently chosen. */
export function openSignal(sel: Selected[], open: number | null): number | null {
  return open != null && sel.some(s => s.n === open) ? open : sel[0]?.n ?? null
}
/** The chosen signals as pills, in the order chosen. With open set, a pill opens its signal; × removes it. */
export function pills(m: Model, sel: Selected[], act: PanelActions, open: number | null): HTMLElement {
  const c = el('div', 'pills')
  for (const s of [...sel].reverse()) {
    const name = m.data.nets[s.n], on = s.n === open, p = el('span', 'pill' + (on ? ' on' : '')); p.dataset.n = String(s.n)
    p.style.setProperty('--pc', s.c)
    const disp = displayName(m.data, s.n), gen = !disp && generated(name), shown = netLong(m.data, s.n), count = pinCount(m, m.nets[s.n].pins.length)
    const lab = disp ? el('span', 'dname') : el('span', gen ? 'sd' : '', gen ? 'unnamed net: ' + joinsText(m.data, s.n, undefined, 2) : name); if (disp) lab.append(disp, ' ', el('span', 'orig', name))
    const b = el('button', 'pb'); b.append(swatch(s.c), lab, el('span', 'pn', String(m.nets[s.n].pins.length)))
    b.title = shown + ', ' + count; b.setAttribute('aria-label', shown + ', ' + count)
    if (open != null) { b.setAttribute('aria-pressed', String(on)); b.onclick = () => act.openSignal?.(s.n) } else { b.tabIndex = -1; p.classList.add('still') }
    const x = el('button', 'px', '×'); x.setAttribute('aria-label', 'Remove ' + name); x.title = 'Remove ' + name
    x.onclick = () => {   // the list redraws; keep the keyboard in the pills
      act.toggle(s.n)
      ;(document.querySelector<HTMLElement>('#out .pill.on .pb') ?? document.querySelector<HTMLElement>('#out .pill .px'))?.focus()
    }
    p.append(b, x); c.append(p)
  }
  return c
}
const plural = (n: number, one: string, many = one + 's') => n + ' ' + (n === 1 ? one : many)
const check = (id: string, text: string, on: boolean, f: (on: boolean) => void) => {
  const l = el('label', 'c'), i = el('input', 'checkbox checkbox-xs checkbox-primary'); i.type = 'checkbox'; i.id = id; i.checked = on; i.onchange = () => f(i.checked)
  l.append(i, text); return l
}

/** The search results, the chosen signals, or the help text. */
export function renderList(out: HTMLElement, m: Model, query: string, sel: Selected[], act: PanelActions, notice = '', open: number | null = null, thru: ThroughPanel | null = null): string {
  out.replaceChildren()
  if (notice) out.append(el('p', 'm notice', notice))
  const names = m.data.nets
  if (query.trim()) {
    const r = search(m, query)
    out.append(el('h2', '', 'Parts (' + r.partCount + ')'))
    const port = new Map((m.data.pinouts?.ports ?? []).map(q => [q.ref, q.name]))
    for (const x of r.parts) out.append(row([refBoth(m.data, x.ref), ...(act.noted?.(x.ref) ? [el('span', 'nmark', ' ⚑')] : [])], port.get(x.ref) ?? valueLabel(x.val), () => { act.go(x); act.openPart(x) }))
    out.append(el('h2', '', 'Signals (' + r.signalCount + ')'))
    for (const [, i] of r.signals) out.append(row([netNode(m.data, i, el)], pinCount(m, m.nets[i].pins.length), () => act.toggle(i)))
    if (r.more) out.append(el('p', 'm', 'Showing the first 80 of each. Type more to narrow it down.'))
    return `${r.partCount} parts and ${r.signalCount} signals found.`
  }
  if (!sel.length) {
    out.append(el('p', 'm', 'Click a pad, via or trace to follow its signal. Click it again to remove it. Up to 8 signals can be shown at once.'),
      el('p', 'm', 'Solid lines are on the side you are viewing. Dashed lines are on another layer.'),
      el('p', 'm', 'Search finds parts by reference (U152), value (74F244, Gary) or port (serial), and signals by name (_KBRST).'),
      el('p', 'm', 'Open a part to see lines to every other part it shares a signal with.'))
    return ''
  }
  open = openSignal(sel, open)
  out.append(pills(m, sel, act, open))
  if (sel.length > 1) renderShared(out, m, sel, act)
  const s = sel.find(q => q.n === open)!, n = m.nets[s.n], h = el('h2', 'sigh')
  const lab = el('span'); lab.append(netNode(m.data, s.n, el), ' (' + pinCount(m, n.pins.length) + ')')
  h.append(swatch(s.c), lab); out.append(h)
  nameHelp(out, m, s.n, act)
  const ev = voltsOn(m, s.n)
  if (ev) { const q = el('p', 'm volts'); q.title = VOLT_NOTE; q.append(el('b', '', 'Expected: ' + voltShort(ev)), el('span', 'sd', ' · ' + voltWhy(ev))); out.append(q) }
  const sh = act.sheets?.(s.n); if (sh) out.append(sh)
  if (thru && act.through) renderThrough(out, m, s, thru, act)
  for (const d of [...n.pins].sort((a, b) => natural(a.part.ref, b.part.ref) || natural(a.n, b.n)).slice(0, 400))
    out.append(row([refText(m.data, d.part.ref) + ' ' + m.pin + ' ' + d.n + ' ', el('span', 'sd', sideOf(d))], valueLabel(d.part.val), () => act.go(d.part, d)))
  if (n.pins.length > 400) out.append(el('p', 'm', 'Showing the first 400.'))
  return ''
}

/** The parts every followed signal touches, with their pins on each, marked on the board. Direct connections only. */
function renderShared(out: HTMLElement, m: Model, sel: Selected[], act: PanelActions) {
  const ss = [...sel].reverse(), on = shared(m, ss.map(x => x.n))   // in the order the pills show
  const det = el('details', 'grp shared'); det.open = true
  det.append(el('summary', '', `Parts on all ${sel.length} signals (${on.length})`))
  if (!on.length) det.append(el('p', 'm', `No part is on all ${sel.length} signals.`))
  for (const x of on.slice(0, 60)) {
    const r = el('button', 'r prow2 st'), a = el('span'), z = el('span', 'pend')
    a.append(el('b', '', refText(m.data, x.part.ref) + ' '), grey(valueLabel(x.part.val)))
    x.pins.forEach((ps, i) => { z.append(swatch(ss[i].c), (ps.length === 1 ? m.pin + ' ' : m.pin + 's ') + ps.map(d => d.n).join(', ') + ' ') })
    r.append(a, z); r.title = ss.map((q, i) => netText(m.data, q.n) + ': ' + x.pins[i].map(d => d.n).join(', ')).join('; ')
    r.onclick = () => act.openPart(x.part)
    det.append(r)
  }
  if (on.length > 60) det.append(el('p', 'm', `and ${on.length - 60} more`))
  if (on.length) det.append(el('p', 'm', 'Marked on the board. Only direct connections: a link through another part is not counted.'))
  out.append(det)
}

/** The switch for following the open signal through series parts, and where it leads: "through R123" and the net beyond,
 *  each a button that follows that net as a signal of its own; then what stopped it, and why. */
function renderThrough(out: HTMLElement, m: Model, s: Selected, t: ThroughPanel, act: PanelActions) {
  const sw = el('div', 'sw2 thru'), c = check('thru', 'Through series parts', t.on, on => act.through!(on, t.depth))
  c.title = 'Follow the signal on through resistors, ferrites, inductors, diodes and resistor packs whose wiring is known, to the net beyond'
  sw.append(c)
  if (t.on) {
    const l = el('label', 'c'), q = el('select', 'select select-xs'); q.id = 'thrud'; q.setAttribute('aria-label', 'How many parts deep')
    for (const k of [1, 2, 3]) q.append(new Option(k === 1 ? 'one part deep' : k + ' parts deep', String(k)))
    q.value = String(t.depth); q.onchange = () => act.through!(true, +q.value); l.append(q); sw.append(l)
  }
  out.append(sw)
  if (!t.on) return
  if (t.power || !t.t) { out.append(el('p', 'm', 'Power and ground are not followed through parts.')); return }
  const { hops, stops } = t.t, by = new Map(hops.map(h => [h.net, h]))
  if (!hops.length) out.append(el('p', 'm', 'No series part passes this signal on' + (stops.length ? ' (see why below).' : '.')))
  else {
    out.append(el('h3', 'gh', `Beyond series parts (${new Set(hops.map(h => h.net)).size})`))
    for (const h of hops) {
      const r = el('button', 'r st thop'), a = el('span'), via = refText(m.data, h.via.ref)
      a.append(swatch(s.c), el('b', '', 'through ' + via + ' '))
      if (h.depth > 1) { const back = by.get(h.fromNet); a.append(el('span', 'sd', `(after ${back ? refText(m.data, back.via.ref) : '…'}) `)) }
      a.append('→ ', netLabel(m, h.net))
      r.append(a, el('span', 'pend', `${m.pin} ${h.from.n} → ${h.to.n} · ${pinCount(m, m.nets[h.net].pins.length)}`))
      r.dataset.n = String(h.net); r.title = `Follow ${netText(m.data, h.net)}, reached through ${via} (${m.pin} ${h.from.n} to ${h.to.n})`
      r.onclick = () => act.toggle(h.net)
      out.append(r)
    }
    out.append(el('p', 'm hint', 'Dashed on the board. Click one to follow it as a signal of its own.'))
  }
  if (stops.length) {
    const det = el('details', 'grp thstop'); det.append(el('summary', '', `Not followed (${stops.length}): ` + stops.slice(0, 6).map(x => x.part.ref).join(', ') + (stops.length > 6 ? ' …' : '')))
    for (const x of stops) { const r = row([el('b', '', refText(m.data, x.part.ref) + ' ')], x.why, () => act.openPart(x.part)); r.classList.add('st'); det.append(r) }
    out.append(det)
  }
}

/** A part's value without the catalogue prefixes ("IC, SM, LSI, CIA 8520A-1" -> "CIA 8520A-1"). */
export function cleanValue(v: string) {
  const NOISE = new Set(['IC', 'SM', 'SMD', 'LSI', 'CSG', 'MOS', 'TH', 'DIP', 'PLCC', 'QFP', 'SOIC'])
  const t = v.split(',').map(x => x.trim()).filter(Boolean)
  while (t.length > 1 && NOISE.has(t[0].toUpperCase())) t.shift()
  return t.join(' ')
}
const and = (xs: string[]) => xs.length < 2 ? xs.join('') : xs.slice(0, -1).join(', ') + ' and ' + xs[xs.length - 1]
/** For a pin whose netlist name its copper contradicts (Chris's boards: tools/amigapcb_board.py), what each says;
 *  null where they agree. The pin stays without a net: which one is right is for the board to tell. Where no name wins
 *  on the copper, it says what the copper joins, so the rest of the signal and the odd pins out can still be found. */
export function disputeText(d: { nets: string[]; disputed?: Dispute[]; sheet_same_revision?: boolean }, ref: string, pin: string): string | null {
  const x = d.disputed?.find(y => y[0] === ref && y[1] === pin); if (!x) return null
  return copperText(d, x) + sheetSays(x, !!d.sheet_same_revision)
}
/** Strictly the same name, as tools/pinouts.py norm compares them: the sheet path and case aside, and the active-low marks
 *  ~X, _X and X* are one polarity (all _X); GND and GROUND are the only alias. STERM is not _STERM (the other polarity)
 *  and A(1) is not A1: a looser match would claim "designed so" on more than the data shows. */
export const sameName = (a: string, b: string) => {
  const f = (n: string) => {
    n = (n.split('/').pop() ?? '').trim()
    const low = n.startsWith('~') || n.startsWith('_') || n.endsWith('*')
    n = (low ? '_' : '') + n.replace(/^[~_]+/, '').replace(/\*+$/, '').toUpperCase()
    return n === 'GROUND' ? 'GND' : n
  }
  return f(a) === f(b)
}
/** What the schematic has at a disputed pin, as a sentence to add, or '' where the sheet does not know. The sheet's name is
 *  shown as the data has it (GND for the netlist's GROUND). Same revision: the design; another revision: a suggestion. */
function sheetSays(x: Dispute, same: boolean): string {
  const s = x[5]; if (!s || !s[0].trim()) return ''
  const pg = `page ${s[1] + 1}`, nc = s[0].toUpperCase() === 'NC'
  if (!same) return nc ? ` The schematic, for another revision (${pg}), has it not connected.` : ` The schematic, for another revision (${pg}), suggests ${s[0]}.`
  if (nc) return ` The schematic (${pg}) has it not connected.`
  return sameName(s[0], x[2]) ? ` The schematic (${pg}) has it on ${s[0]}: designed so, but the copper here goes elsewhere.`
    : ` The schematic (${pg}) has it on ${s[0]}, not ${x[2]} as the netlist says.`
}
/** For a pin the schematic settled (it agrees with the pin's copper and the netlist name): a line saying so; else null. */
export function sheetText(d: Pick<BoardData, 'nets' | 'parts' | 'from_sheet'>, ref: string, pin: string): string | null {
  const f = d.from_sheet?.find(y => y[0] === ref && y[1] === pin); if (!f) return null
  const net = d.parts.find(p => p[0] === ref)?.[3].find(q => q[0] === pin)?.[8] ?? -1; if (net < 0) return null
  return `On ${d.nets[net]} from the schematic (page ${f[2] + 1}), where it agrees with the copper; the netlist and copper disagreed here.`
}
/** Where on the schematic a disputed or settled pin's line points, if anywhere. */
export function sheetSpot(d: Pick<BoardData, 'disputed' | 'from_sheet'>, ref: string, pin: string): SheetSpot | null {
  const f = d.from_sheet?.find(y => y[0] === ref && y[1] === pin); if (f) return [f[2], f[3], f[4]]
  const s = d.disputed?.find(y => y[0] === ref && y[1] === pin)?.[5]; return s && s[0].trim() ? [s[1], s[2], s[3]] : null
}
/** A line as a paragraph, its "page N" a button that opens the schematic at the spot where it can be shown. */
function sheetPara(text: string, at: SheetSpot | null, act: PanelActions): HTMLElement {
  const p = el('p', 'm'), go = at && act.sheetAt?.(at), k = at ? text.lastIndexOf(`(page ${at[0] + 1})`) + 1 : 0
  if (!go || k < 1) { p.textContent = text; return p }
  const w = `page ${at![0] + 1}`, b = el('button', 'lnk', w); b.setAttribute('aria-label', `Show this pin on the schematic, ${w}`); b.onclick = go
  p.append(text.slice(0, k), b, text.slice(k + w.length)); return p
}
function copperText(d: { nets: string[] }, x: Dispute): string {
  if (x[3] >= 0 || !x[4]?.length) return `The netlist says ${x[2]}, but its copper joins it to ${x[3] >= 0 ? d.nets[x[3]] : 'pins named otherwise'}. Check on the board.`
  const all = (n: number, ps: string[]) => ps.length === n
  const bits = x[4].map(([nm, n, ps]) => nm === x[2] ? `${n} other ${nm} pin${n > 1 ? 's' : ''}${all(n, ps) ? ` (${ps.join(', ')})` : ''}`
    : all(n, ps) && n <= 3 ? ps.map(p => `${p} (${nm || 'no name'})`).join(', ')
    : `${n} ${nm || 'unnamed'} pins`)
  return `The netlist says ${x[2]}, but its copper joins it to ${and(bits)}. They cannot all be right: check on the board.`
}
/** A signal's name: its display name with the original after it, or the original, greyed when a tool made it. */
const netLabel = (m: Model, n: number, short = false): Node => netNode(m.data, n, el, { short })
/** For a tool-named net with no display name: what the schematic suggests (its page a link to the sheet where it can be
 *  shown), and a link to suggest a name in a new GitHub issue. */
function nameHelp(out: HTMLElement, m: Model, n: number, act: PanelActions) {
  if (n < 0 || !generated(m.data.nets[n]) || displayName(m.data, n)) return
  const s = suggestion(m.data, n); if (s) { const p = sheetPara(s.text, s.at, act); p.classList.add('suggest'); out.append(p) }
  const pins = [...m.nets[n].pins].sort((a, b) => natural(a.part.ref, b.part.ref) || natural(a.n, b.n)).map(d => d.part.ref + '.' + d.n)
  const a = link('Suggest a name', suggestUrl(m.data, act.boardName?.() ?? m.data.id, n, pins)); a.className = 'sname'
  a.title = 'Opens a short GitHub form with this net and its pins filled in: type (or confirm) the name and submit'
  const p = el('p', 'm'); p.append(a); out.append(p)
}

/** Two-pin passives (resistors, capacitors, inductors, ferrites, fuses, diodes) by their reference's letters. */
const PASSIVE = new Set(['R', 'C', 'L', 'LF', 'FB', 'F', 'D'])
/** The net both pins of a two-pin passive are on, or -1. Only a known net counts: an unknown or disputed pin (-1) never does.
 *  Such a part would be shorted, so the data is likely wrong there, or the part is a link: the panel says so, nothing more. */
export function sameNetPassive(p: { ref: string; pads: { net: number }[] }): number {
  const k = /^([A-Za-z]+)\d/.exec(p.ref)?.[1].toUpperCase()
  if (!k || !PASSIVE.has(k) || p.pads.length !== 2) return -1
  const [a, b] = p.pads; return a.net >= 0 && a.net === b.net ? a.net : -1
}

/** The same-net warning, naming only what the board's data says: the reference, its value where it has one, and the net.
 *  It is called a ferrite bead only where its reference letters (FB) or its value say so, and the text says which;
 *  any other part is "a two-pin part" (owner, 21 December 2026: "if you can name something more specifically, do that -
 *  has to be bound to actual facts"). */
export function sameNetText(ref: string, val: string, net: string, pin: string): string {
  const byRef = /^FB\d/i.test(ref), byVal = !!val && isBead(val)
  const head = `${ref}${val ? ' (' + val + ')' : ''} has both ${pin}s on one net, ${net}, in this board's data. `
  const kind = byRef || byVal
    ? `${byRef && byVal ? 'Its reference (FB) and its value mark' : byRef ? 'Its reference (FB) marks' : 'Its value marks'} a ferrite bead. A ferrite bead is normally fitted between two different nets, `
    : 'A two-pin part is not normally wired that way, '
  return head + kind + 'so the source data may be wrong here, or the part may be fitted as a jumper or link. Check it on the board.'
}

/** One part: a header, its note, its port, its pins with where each goes, and the parts it connects to. */
export function renderPart(out: HTMLElement, m: Model, p: PartM, sel: Selected[], act: PanelActions, notice = '', star: StarPanel | null = null,
  extra: { note?: Node | null; port?: Node | null; sheet?: Node | null; portPins?: Set<string> } = {}) {
  out.replaceChildren()
  if (notice) out.append(el('p', 'm notice', notice))
  const val = cleanValue(p.val), h = el('h2', 'phead'); h.tabIndex = -1
  const pv = el('span', 'pval' + (val ? '' : ' sd novalue'), val || NO_VALUE); if (!val) pv.title = NO_VALUE_WHY
  const fn = friendlyOn() && partName(m.data, p.ref)
  if (fn) h.append(el('span', 'pref', fn), el('span', 'pref2', p.ref), pv); else h.append(el('span', 'pref', p.ref), pv)
  { const v = act.noted?.(p.ref); if (v) h.append(nmark(v)) }
  if (star?.prev) { const b = el('button', 'btn btn-xs', '← ' + star.prev); b.title = 'Back to ' + star.prev; b.setAttribute('aria-label', 'Back to ' + star.prev); b.onclick = act.back; h.append(b) }
  const c = el('button', 'btn btn-xs', 'Close'); c.onclick = act.close; h.append(c)
  out.append(h, el('p', 'psub', (p.th ? 'through-hole' : (p.side ? 'bottom' : 'top') + ' side') + ' · ' + pinCount(m, p.pads.length)))
  const av = addedValue(m.data, p.ref)
  if (av) { pv.classList.add('added'); pv.title = av; out.append(el('p', 'm addedval', av)) }
  const same = sameNetPassive(p)
  if (same >= 0) out.append(el('p', 'm warn samenet', sameNetText(p.ref, val, netLong(m.data, same), m.pin)))
  if (extra.note) out.append(extra.note)
  const ask = el('p', 'm asks'), name = act.boardName?.() ?? m.data.id   // what is missing here, anyone can suggest
  if (kindOf(p.ref) === 0 && !val) {
    const a = link('Suggest a part number', partNumberUrl(m.data, name, p.ref, pinCount(m, p.pads.length))); a.className = 'sname'
    a.title = 'What is printed on the chip, such as 74LS244. Opens a short GitHub form with this part filled in: type the number and submit'; ask.append(a)
  }
  if (kindOf(p.ref) < 2 && !partName(m.data, p.ref)) {
    const a = link('Suggest a friendly name', partUrl(m.data, name, p.ref, val)); a.className = 'sname'
    a.title = 'What people call it, such as Odd CIA. Opens a short GitHub form with this part filled in: type the name and submit'
    if (ask.childNodes.length) ask.append(' · '); ask.append(a)
  }
  if (ask.childNodes.length) out.append(ask)
  if (sel.length) out.append(pills(m, sel, act, null))
  if (star?.s.pair) { renderPair(out, m, star.s.pair, star, act); if (extra.sheet) out.append(extra.sheet); return }
  if (extra.port) out.append(extra.port)
  const pads = [...p.pads].sort((a, b) => natural(a.n, b.n)).filter(d => !extra.portPins?.has(d.n))
  if (pads.length) {
    out.append(el('h2', '', (extra.portPins ? 'Other ' + m.pin + 's' : pinsTitle(m)) + ' (' + pads.length + ')'))
    if (m.pin === 'pad') out.append(el('p', 'm', FILE_ORDER))
    const colour = new Map(sel.map(s => [s.n, s.c])), list = el('div', 'pins2')
    for (const d of pads) list.append(pinRow(m, p, d, colour.get(d.net), star?.pin === d, act))
    out.append(list)
  }
  if (star) renderStar(out, m, star, act)
  if (extra.sheet) out.append(extra.sheet)
}

/** What can't be said about two parts: pins of either with no known signal might link them, so they are counted, not guessed. */
export function pairUnknown(m: Model, p: Pair): string {
  const one = (o: PartM, n: number) => `${o.ref} has ${plural(n, m.pin)} with no known connection`
  const parts = [p.unknownA ? one(p.a, p.unknownA) : '', p.unknownB ? one(p.b, p.unknownB) : ''].filter(Boolean)
  return parts.length ? parts.join(' and ') + '; whether ' + (p.unknownA + p.unknownB === 1 ? 'it links' : 'those link') + ' the two is unknown.' : ''
}
/** The pair's three views of the board: the label and what it shows. */
export const PAIR_VIEWS: [string, string][] = [
  ['Whole board', 'The whole board, the traces between the two in colour'],
  ['Hide other parts', 'Hide every other part: their outlines, labels and the printed silkscreen. The copper stays'],
  ['Only these traces', 'Only the two parts and the traces, vias and pads of the signals between them, to check each for a break'],
]
/** Only the signals two parts share, pin to pin: a row per signal, power folded away at the end. Nothing is inferred. */
function renderPair(out: HTMLElement, m: Model, p: Pair, t: StarPanel, act: PanelActions) {
  const sig = p.rows.filter(r => !r.power), pw = p.rows.filter(r => r.power)
  const A = refText(m.data, p.a.ref), B = refText(m.data, p.b.ref)
  const h = el('h2', 'pairh'); h.tabIndex = -1; h.append(`${A} ↔ ${B} (${plural(sig.length, 'signal')})`)
  const all = el('button', 'btn btn-xs', 'All of ' + p.a.ref); all.title = `Back to all of ${p.a.ref}'s connections`; all.onclick = () => act.pair?.(null)
  const open = el('button', 'btn btn-xs', 'Open ' + p.b.ref); open.onclick = () => act.openPart(p.b)
  const sub = el('p', 'psub'); sub.append(B + ': ', valueLabel(p.b.val)); h.append(all, open); out.append(h, sub)
  const sw = el('div', 'sw2'); sw.append(check('stl', 'Lines on the board', t.on, act.starLines), check('stp', powerWords(m)[0], t.withPower, act.starPower)); out.append(sw)
  if (act.pairView) {   // what the board shows: in the panel, never over the board
    const g = el('div', 'pview join'), cur = t.view ?? 0; g.setAttribute('role', 'group'); g.setAttribute('aria-label', 'On the board')
    PAIR_VIEWS.forEach(([label, why], v) => {
      const b = el('button', 'btn btn-xs join-item' + (v === cur ? ' btn-primary' : ''), label); b.dataset.pv = String(v); b.title = why
      b.setAttribute('aria-pressed', String(v === cur)); b.onclick = () => act.pairView!(v as PairView); g.append(b)
    })
    out.append(g)
  }
  const pins = (ds: PadM[]) => (ds.length === 1 ? m.pin + ' ' : m.pin + 's ') + ds.map(d => d.n).join(', ')
  const line = (r: Pair['rows'][number]) => {
    const b = el('button', 'r prow2'), a = el('span'), z = el('span', 'pend')
    const c = t.colours?.get(r.net); if (c) a.append(swatch(c))
    a.append(el('b', '', pins(r.a) + ' '), netLabel(m, r.net)); z.append('→ ' + B + ' ' + pins(r.b))
    b.append(a, z); b.title = 'Follow ' + netText(m.data, r.net); b.onclick = () => act.toggle(r.net); return b
  }
  if (!p.rows.length) out.append(el('p', 'm', `No direct connection between ${p.a.ref} and ${p.b.ref} is known.`))
  else if (!sig.length) out.append(el('p', 'm', `They share only ${powerWords(m)[1]}.`))
  for (const r of sig) out.append(line(r))
  if (pw.length) {
    const det = el('details', 'grp'); det.open = t.withPower
    det.append(el('summary', '', powerWords(m)[0] + ' (' + pw.length + '): ' + pw.map(r => netText(m.data, r.net)).join(', ')))
    for (const r of pw) det.append(line(r)); out.append(det)
  }
  const u = pairUnknown(m, p); if (u) out.append(el('p', 'm', u))
  out.append(el('p', 'm', 'Only direct connections are listed: a link through another part, such as a resistor or a buffer, is not.'))
}

/** "R400.2, C400A.1, C400B.1 +3": the other ends of a pin's signal. */
function ends(m: Model, d: PadM, max = 3) {
  if (d.net < 0) return ''
  const o = m.nets[d.net].pins.filter(q => q !== d), s = o.slice(0, max).map(q => refText(m.data, q.part.ref) + '.' + q.n).join(', ')
  return o.length ? '→ ' + s + (o.length > max ? ' +' + (o.length - max) : '') : 'only this ' + m.pin
}
/** One pin: number, signal, where it goes. The chosen pin opens in place with every other end, Follow and Note. */
function pinRow(m: Model, p: PartM, d: PadM, colour: string | undefined, cur: boolean, act: PanelActions): HTMLElement {
  const box = el('div', 'prow' + (cur ? ' open' : ''))
  const r = el('button', 'r'), a = el('span'), b = el('span', 'pend', ends(m, d))
  if (colour) a.append(swatch(colour))
  a.append(el('b', '', d.n + ' '), netLabel(m, d.net, true))   // short: the row's end already says where it goes
  { const v = act.noted?.(p.ref, d.n); if (v) a.append(nmark(v)) }
  r.append(a, b); r.dataset.n = d.n; r.onclick = () => act.pin(p, d)
  if (cur) { r.classList.add('cur'); r.setAttribute('aria-current', 'true'); r.setAttribute('aria-expanded', 'true') }
  box.append(r)
  if (cur) {
    const more = el('div', 'pmore'), bar = el('div', 'pbtns')
    if (d.net >= 0) {
      const on = !!colour, f = el('button', 'btn btn-xs', on ? 'Stop following' : 'Follow signal'); f.onclick = () => act.toggle(d.net); bar.append(f)
    }
    if (act.notePin) { const n = el('button', 'btn btn-xs', act.noted?.(p.ref, d.n) ? 'Edit note' : '+ Note'); n.onclick = () => act.notePin!(p, d); bar.append(n) }
    more.append(bar)
    if (d.net < 0) more.append(el('p', 'm', 'No known connection in this board\'s data.'))
    else {
      const t = sheetText(m.data, p.ref, d.n); if (t) more.append(sheetPara(t, sheetSpot(m.data, p.ref, d.n), act))
      nameHelp(more, m, d.net, act)
      const o = m.nets[d.net].pins.filter(q => q !== d).sort((x, y) => kindOf(x.part.ref) - kindOf(y.part.ref) || natural(x.part.ref, y.part.ref) || natural(x.n, y.n))
      if (!o.length) more.append(el('p', 'm', 'No other ' + m.pin + ' is on this signal.'))
      for (const q of o.slice(0, 40)) more.append(row([refText(m.data, q.part.ref) + ' ' + m.pin + ' ' + q.n + ' '], cleanValue(q.part.val) || sideOf(q), () => act.openPart(q.part)))
      if (o.length > 40) more.append(el('p', 'm', `and ${o.length - 40} more`))
    }
    box.append(more)
  }
  return box
}

/** The parts the open part shares signals with: chips, then connectors, then the rest folded away. Nothing is inferred. */
function renderStar(out: HTMLElement, m: Model, t: StarPanel, act: PanelActions) {
  const { s, pin } = t, names = (ns: number[]) => ns.map(n => netText(m.data, n)).join(', ')
  out.append(el('h2', '', 'Connected parts (' + s.dests.length + ')'))
  const [sw1, sw2] = powerWords(m)
  const sw = el('div', 'sw2'), pw = check('stp', sw1 + (s.left.length && !t.withPower ? ' (' + names(s.left) + ' hidden)' : ''), t.withPower, act.starPower)
  if (pin) { pw.querySelector('input')!.disabled = true; pw.title = 'A chosen pin always shows its own signal' }
  sw.append(check('stl', 'Lines on the board', t.on, act.starLines), pw); out.append(sw)
  if (act.pair && s.dests.length && !pin) out.append(el('p', 'm hint', 'Shift-click another part, here or on the board, to see only the connections between the two.'))
  if (pin) {
    const p = el('p', 'm'), b = el('button', 'lnk', 'Show all ' + m.pin + 's'); b.onclick = act.allPins
    p.append('Only ' + m.pin + ' ' + pin.n + (pin.net < 0 ? ', no known connection' : ' (' + netLong(m.data, pin.net, { ref: pin.part.ref, pin: pin.n }) + ')') + '. ', b); out.append(p)
  }
  const onlyPower = s.unconnected ? `Its connected ${m.pin}s are ${sw2} only.` : `All its ${m.pin}s are ${sw2}.`
  const dt = pin && pin.net < 0 ? disputeText(m.data, pin.part.ref, pin.n) : null
  if (!s.dests.length) out.append(dt ? sheetPara(dt, sheetSpot(m.data, pin!.part.ref, pin!.n), act) : el('p', 'm', pin ? (pin.net < 0 ? `This ${m.pin} has no known connection.` : 'No other part is on this signal.')
    : s.left.length ? onlyPower + ` Tick ${sw1} to see those.` : 'No other part shares a signal with it.'))
  const dest = (d: typeof s.dests[number]) => {
    const to = pin ? (d.pads.length === 1 ? m.pin + ' ' : m.pin + 's ') + d.pads.map(q => q.n).join(', ') : plural(d.nets.length, 'signal')
    const r = row([refText(m.data, d.part.ref) + ' ', grey(valueLabel(d.part.val)), ...(act.noted?.(d.part.ref) ? [el('span', 'nmark', ' ⚑')] : [])], to, () => act.openPart(d.part))
    r.onclick = e => act.pair && (e.shiftKey || e.metaKey) ? act.pair(d.part) : act.openPart(d.part)
    r.classList.add('st'); r.title = names(d.nets.slice(0, 40)) + (d.nets.length > 40 ? ' …' : '')
    r.onmouseenter = r.onfocus = () => act.hot(d.part); r.onmouseleave = r.onblur = () => act.hot(null)
    return r
  }
  const groups: [string, typeof s.dests][] = [['Chips', s.dests.filter(d => kindOf(d.part.ref) === 0)], ['Connectors', s.dests.filter(d => kindOf(d.part.ref) === 1)], ['Other parts', s.dests.filter(d => kindOf(d.part.ref) === 2)]]
  for (const [name, ds] of groups) {
    if (!ds.length) continue
    if (name === 'Other parts' && !t.allRows && s.dests.length > ds.length) {   // passives fold away when there are chips or connectors too
      const det = el('details', 'grp'); det.append(el('summary', '', name + ' (' + ds.length + '): ' + ds.slice(0, 6).map(d => d.part.ref).join(', ') + (ds.length > 6 ? ' …' : '')))
      det.addEventListener('toggle', () => { if (det.open && det.childElementCount === 1) for (const d of ds) det.append(dest(d)) })
      out.append(det); continue
    }
    out.append(el('h3', 'gh', name + ' (' + ds.length + ')'))
    for (const d of t.allRows ? ds : ds.slice(0, STAR_ROWS)) out.append(dest(d))
    if (!t.allRows && ds.length > STAR_ROWS) { const b = el('button', 'lnk', 'Show all ' + ds.length); b.onclick = act.allRows; const q = el('p', 'm'); q.append(b); out.append(q) }
  }
  if (s.unconnected && !pin) out.append(el('p', 'm', plural(s.unconnected, m.pin) + (s.unconnected === 1 ? ' has' : ' have') + ' no known connection, so ' + (s.unconnected === 1 ? 'it draws' : 'they draw') + ' no line.'))
}

/** For a board whose linked schematic is of another revision: the board's own note on it, and that names and numbers on the
 *  sheets may differ; null for a schematic of the board's own revision, or none. Never says what differs: only that it may. */
export function revisionNote(s: { set: string; same_revision: boolean; note?: string } | null | undefined): string | null {
  if (!s || s.same_revision) return null
  return (s.note ?? 'This schematic is for another revision of the board.') + ' Pin names and part numbers on the sheets may differ from this board.'
}

/** For a part whose value this project added (values.yaml): where it comes from and how it was checked; else null. */
export function addedValue(d: BoardData, ref: string): string | null {
  const a = d.added_values?.find(x => x[0] === ref)
  return a ? `Value added by Amiga Board View; the source data has none. From ${a[1]}. ${a[2]}` : null
}

/** One line on the part values this project added to the board, for its source description; null when none. */
export function valuesNote(b: BoardMeta): string | null {
  if (!b.values?.count) return null
  const f = b.values.from, from = f.length > 1 ? f.slice(0, -1).join(', ') + ' and ' + f[f.length - 1] : f[0]
  return `Part values: ${b.values.count} added by Amiga Board View, where the source data has none, from ${from}. Each part says how its value was checked.`
}

/** Where the board comes from and under what licence, with links. */
export function renderInfo(info: HTMLElement, b: BoardMeta) {
  const src = el('div', '', 'Source: ')
  src.append(link(b.credit, b.source_url), ' (', link(b.licence, b.licence_url), ').')
  info.replaceChildren(el('div', '', b.kind + '.'), src)
  if (b.silkscreen) info.append(el('div', '', `Silkscreen: ${b.silkscreen}.`))
  if (b.exposed) info.append(el('div', '', `Exposed metal: the solder mask openings in ${b.exposed}, those on pads left out.`))
  if (b.schematic_url) info.append(link('Original schematics on AmigaWiki', b.schematic_url))
  if (b.note) info.append(el('div', '', b.note))
  const rn = revisionNote(b.schematic); if (rn) info.append(el('div', 'revnote', rn))
  const vn = valuesNote(b); if (vn) info.append(el('div', 'valnote', vn))
  if (b.models?.length) {   // credit for the 3D models drawn on this board
    const d = el('div', '', 'Some 3D parts are models by ')
    b.models.forEach((x, i) => {
      d.append(i ? (i === b.models!.length - 1 ? ' and ' : ', ') : '', x.url ? link(x.by, x.url) : x.by, ' (', x.licence_url ? link(x.licence, x.licence_url) : x.licence, ')')
      if (x.parts?.length) d.append(`: ${x.parts.join(', ')}`)   // which parts, where the credit asks for them (LCSC/EasyEDA)
    })
    d.append('.'); info.append(d)
  }
}

/** The boards table in the About dialog. */
export function renderAbout(box: HTMLElement, boards: BoardMeta[]) {
  const t = el('table'), hr = el('tr')
  for (const x of ['Board', 'What it is', 'Source and licence']) hr.append(el('th', '', x))
  t.append(hr)
  for (const b of boards) {
    const r = el('tr'), src = el('td')
    src.append(link(b.credit, b.source_url), ' (', link(b.licence, b.licence_url), ')')
    const what = el('td', '', b.kind); if (b.note) what.append(el('div', 'm', b.note))
    const rn = revisionNote(b.schematic); if (rn) what.append(el('div', 'm', rn))
    const vn = valuesNote(b); if (vn) what.append(el('div', 'm', vn))
    r.append(el('td', '', b.name), what, src); t.append(r)
  }
  box.replaceChildren(t)
}
/** A noted part or pin: a flag, or its status (OK, Bad, Check) as a small sign in its shape and colour. */
function nmark(v: boolean | Status): HTMLElement {
  const m = el('span', 'nmark')
  if (v === true) { m.textContent = ' ⚑'; return m }
  const d = STATUS[v as Status], b = el('span', 'qsg qsg-' + d.shape, d.sign); b.style.background = d.colour
  m.setAttribute('role', 'img'); m.setAttribute('aria-label', d.word); m.title = d.word; m.append(' ', b); return m
}
