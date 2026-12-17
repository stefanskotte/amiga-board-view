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

/** A board's description less what its label already says ("Original Commodore board, marked beta" → "Marked beta"). */
export function detailOf(kind: string): string {
  const m = /^(original commodore board|open design)[,:]?\s*/i.exec(kind)
  if (!m) return kind
  const r = kind.slice(m[0].length)
  return r ? r[0].toUpperCase() + r.slice(1) : ''
}

/** Boards grouped by machine in the usual order; within a machine, Commodore's own boards first, then the list's order. */
export function groupBoards<T extends { name: string; kind: string }>(boards: T[]): [string, T[]][] {
  const g = new Map<string, T[]>()
  for (const b of boards) { const m = machineOf(b.name); g.set(m, [...(g.get(m) ?? []), b]) }
  const rank = (b: T) => (originOf(b.kind) === 'Commodore original' ? 0 : 1)
  return ORDER.filter(m => g.has(m)).map(m => [m, g.get(m)!.map((b, i) => [b, i] as const).sort((a, c) => rank(a[0]) - rank(c[0]) || a[1] - c[1]).map(x => x[0])])
}

/** Fill the board part of the start page. */
export function renderHome(box: HTMLElement, boards: BoardMeta[], o: { last: BoardMeta | null; offline: boolean; open: (id: string) => void }) {
  box.replaceChildren()
  if (o.last) {
    const c = el('button', 'btn btn-primary hcont'); c.append('Continue with ', el('b', '', o.last.name))
    c.onclick = () => o.open(o.last!.id); box.append(c)
  }
  for (const [m, list] of groupBoards(boards)) {
    const sec = el('section', 'hm'), h = el('h3', '', m); sec.append(h)
    const grid = el('div', 'hcards')
    for (const b of list) {
      const a = el('a', 'hcard'); a.href = '#board=' + encodeURIComponent(b.id)
      a.onclick = e => { if (e.button || e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); o.open(b.id) }
      a.append(el('b', '', b.name))
      const what = originOf(b.kind); if (what) a.append(el('span', 'hk', what))
      const more = detailOf(b.kind); if (more) a.append(el('span', 'hd', more))
      const tags = el('span', 'htags')
      if (b.schematic && !o.offline) tags.append(el('span', 'badge badge-sm', 'Schematic'))
      if (b.ports) tags.append(el('span', 'badge badge-sm', 'Port pinouts'))
      if (tags.childNodes.length) a.append(tags)
      grid.append(a)
    }
    sec.append(grid); box.append(sec)
  }
}
