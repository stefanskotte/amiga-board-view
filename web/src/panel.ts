import type { Model, PadM, PartM } from './model'
import type { Selected } from './render'
import { natural, search } from './search'
import type { BoardMeta } from './types'

export interface PanelActions { go(o: PartM, d?: PadM): void; openPart(o: PartM): void; toggle(n: number): void; back(): void }

export const el = <K extends keyof HTMLElementTagNameMap>(t: K, c = '', x?: string) => {
  const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e
}
const row = (a: string, b: string, f: () => void) => { const r = el('button', 'r'); r.append(el('span', '', a), el('span', '', b)); r.onclick = f; return r }
const link = (text: string, href: string) => { const a = el('a', '', text); a.href = href; a.target = '_blank'; a.rel = 'noopener'; return a }

/** The search results, the chosen signals, or the help text. A port of the original list(). */
export function renderList(out: HTMLElement, m: Model, query: string, sel: Selected[], act: PanelActions, notice = '') {
  out.replaceChildren()
  if (notice) out.append(el('p', 'm notice', notice))
  const names = m.data.nets
  if (query.trim()) {
    const r = search(m, query)
    out.append(el('h2', '', 'Parts (' + r.partCount + ')'))
    for (const x of r.parts) out.append(row(x.ref, x.val, () => { act.go(x); act.openPart(x) }))
    out.append(el('h2', '', 'Signals (' + r.signalCount + ')'))
    for (const [x, i] of r.signals) out.append(row(x, m.nets[i].pins.length + ' pins', () => act.toggle(i)))
    if (r.more) out.append(el('p', 'm', 'Showing the first 80 of each. Type more to narrow it down.'))
    return
  }
  if (!sel.length) {
    out.append(el('p', 'm', 'Click a pad, via or trace to follow its signal. Click it again to remove it. Up to 8 signals can be shown at once.'),
      el('p', 'm', 'Solid lines are on the side you are viewing. Dashed lines are on another layer.'))
    return
  }
  for (const s of sel) {
    const n = m.nets[s.n], h = el('h2'), w = el('span', 'sw'), x = el('button', '', 'Remove')
    w.style.background = s.c; x.onclick = () => act.toggle(s.n)
    h.append(w, el('span', '', names[s.n] + ' (' + n.pins.length + ' pins)'), x); out.append(h)
    for (const d of [...n.pins].sort((a, b) => natural(a.part.ref, b.part.ref) || natural(a.n, b.n)).slice(0, 400))
      out.append(row(d.part.ref + ' pin ' + d.n, d.part.val, () => act.go(d.part, d)))
  }
}

/** One part and its pins. A port of the original part(). */
export function renderPart(out: HTMLElement, m: Model, p: PartM, sel: Selected[], act: PanelActions) {
  out.replaceChildren()
  const h = el('h2', '', p.ref), b = el('button', '', 'Back'); b.onclick = act.back; h.append(b)
  out.append(h, el('p', 'm', (p.val || 'No value listed') + ', ' + (p.th ? 'through-hole' : (p.side ? 'bottom' : 'top') + ' side') + ', ' + p.pads.length + ' pins'))
  for (const d of [...p.pads].sort((a, b) => natural(a.n, b.n)))
    out.append(row('Pin ' + d.n, d.net < 0 ? 'not connected' : m.data.nets[d.net], () => {
      if (d.net >= 0 && !sel.some(s => s.n === d.net)) act.toggle(d.net)
      act.go(p, d)
    }))
}

/** Where the board comes from and under what licence, with links. */
export function renderInfo(info: HTMLElement, b: BoardMeta) {
  const src = el('div', '', 'Source: ')
  src.append(link(b.credit, b.source_url), ' (', link(b.licence, b.licence_url), ').')
  info.replaceChildren(el('div', '', b.kind + '.'), src)
  if (b.schematic_url) info.append(link('Original schematics on AmigaWiki', b.schematic_url))
  if (b.note) info.append(el('div', '', b.note))
}
