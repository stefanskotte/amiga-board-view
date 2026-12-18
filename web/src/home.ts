/** The start page: what this is, a way back to the last board, every board by machine, and how it works. */
import { el } from './panel'
import type { BoardMeta } from './types'

const ORDER = ['A500', 'A600', 'A1200', 'A2000', 'A3000', 'A4000', 'A4000T', 'CD32', 'Expansions']

/** The machine a board is for, from its name. Anything else (Zorro cards, the A2386 bridgeboard) is an expansion. */
export function machineOf(name: string): string {
  const n = name.toUpperCase()
  if (n.includes('CD32')) return 'CD32'
  if (/4000T/.test(n)) return 'A4000T'
  if (/2386/.test(n)) return 'Expansions'
  for (const m of ['500', '600', '1200', '2000', '3000', '4000']) if (new RegExp(`(^|[^0-9])A?${m}(?![0-9])`).test(n)) return 'A' + m
  return 'Expansions'
}

/** What a board is, from the first words of its own description. */
export function originOf(kind: string): string {
  const k = kind.toLowerCase()
  if (k.startsWith('original commodore')) return 'Commodore original'
  if (k.startsWith('clone')) return 'Clone'
  if (k.startsWith('open remake') || k.startsWith('replica')) return 'Remake'
  if (k.startsWith('open design')) return 'Open design'
  return ''
}

/** Boards grouped by machine in the usual order; within a machine, Commodore's own boards first, then the list's order. */
export function groupBoards<T extends { name: string; kind: string }>(boards: T[]): [string, T[]][] {
  const g = new Map<string, T[]>()
  for (const b of boards) { const m = machineOf(b.name); g.set(m, [...(g.get(m) ?? []), b]) }
  const rank = (b: T) => (originOf(b.kind) === 'Commodore original' ? 0 : 1)
  return ORDER.filter(m => g.has(m)).map(m => [m, g.get(m)!.map((b, i) => [b, i] as const).sort((a, c) => rank(a[0]) - rank(c[0]) || a[1] - c[1]).map(x => x[0])])
}

/** What a board is, in one word for its link: the origin, with "Commodore original" as "Original". */
export function tagOf(kind: string): string {
  const o = originOf(kind)
  return o === 'Commodore original' ? 'Original' : o
}

/** A board link's tooltip: the board's own description, and what it has beyond the board itself. */
export function titleOf(b: { kind: string; schematic?: unknown; ports?: unknown }, offline: boolean): string {
  const has = [b.schematic && !offline ? 'the schematic' : '', b.ports ? 'port pinouts' : ''].filter(Boolean)
  return b.kind.replace(/\.?$/, '.') + (has.length ? ` Has ${has.join(' and ')}.` : '')
}

/** Fill the start page: a way back to the last board (in lastBox, beside the title), and one row of board links per machine. */
export function renderHome(box: HTMLElement, lastBox: HTMLElement, boards: BoardMeta[], o: { last: BoardMeta | null; offline: boolean; open: (id: string) => void }) {
  box.replaceChildren(); lastBox.replaceChildren()
  if (o.last) {
    const c = el('button', 'btn btn-primary btn-sm hcont'); c.append('Continue with ', el('b', '', o.last.name))
    c.onclick = () => o.open(o.last!.id); lastBox.append(c)
  }
  for (const [m, list] of groupBoards(boards)) {
    const sec = el('section', 'hm'); sec.setAttribute('aria-label', m); sec.append(el('h3', '', m))
    const row = el('div', 'hcards')
    for (const b of list) {
      const a = el('a', 'hcard'); a.href = '#board=' + encodeURIComponent(b.id); a.title = titleOf(b, o.offline)
      a.onclick = e => { if (e.button || e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); o.open(b.id) }
      a.append(el('b', '', b.name))   // every board has a schematic, so that is in the tooltip; the rarer port pinouts are marked
      const meta = el('span', 'hmeta'), t = tagOf(b.kind)
      if (b.ports) meta.append(el('span', 'hx', 'pinouts'))
      if (t) meta.append(el('span', 'hk hk-' + t.split(' ')[0].toLowerCase(), t))
      a.append(meta)
      row.append(a)
    }
    sec.append(row); box.append(sec)
  }
}
