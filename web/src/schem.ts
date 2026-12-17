/** Matching a board to the text of its schematic sheets. Pure: no DOM.
 *  Only the PDF's own words are used. Nothing is inferred from the drawing, so pins and wires are never matched. */

/** A word on a sheet: its text and box in PDF points, y down. */
export type Word = [t: string, x0: number, y0: number, x1: number, y1: number]
export interface SchPage { w: number; h: number; words: Word[] }
/** One schematic set as written by tools/schematics.py. */
export interface SchSet { id: string; title: string; revision: string; licence: string; credit: string; credit_url: string; pdf_url: string; pages: SchPage[] }
/** A set in data/sch/index.json. */
export interface SchMeta { id: string; title: string; revision: string; licence: string; licence_url: string; credit: string; credit_url: string; pdf_url: string; pages: number }
/** A word that matches: exact, or only possible (a normalised name, a bus label, a name that is also something else, another revision). */
export interface Hit { page: number; i: number; exact: boolean; alone?: boolean }

/** Is word i on its own, not part of a longer label such as "U176 POWER" (a chip's power pins, drawn apart from it, with
 *  POWER touching the reference underneath)? A word right beside it on the same line, or one touching it above or below,
 *  makes it part of a label. A part's value printed a little below its reference (a gap of a fifth of the text height or
 *  more) does not. */
export function standsAlone(words: Word[], i: number): boolean {
  const [, x0, y0, x1, y1] = words[i], h = y1 - y0, cy = (y0 + y1) / 2, touch = h * 0.2
  return !words.some((w, j) => {
    if (j === i) return false
    const sameLine = Math.abs((w[2] + w[4]) / 2 - cy) < h / 2 && w[1] < x1 + h && w[3] > x0 - h
    const stacked = w[1] < x1 && w[3] > x0 && w[2] < y1 + touch && w[4] > y0 - touch
    return sameLine || stacked
  })
}

/** Where to open a part: a standalone reference on the sheet shown, else on the first sheet that has one, else any. */
export function bestHit(hits: Hit[] | undefined, page: number): Hit | undefined {
  if (!hits?.length) return undefined
  return hits.find(h => h.alone && h.page === page) ?? hits.find(h => h.alone) ?? hits.find(h => h.page === page) ?? hits[0]
}
/** Where a pin's signal opens: on the sheet with the pin's part, at the signal's label nearest the part's reference
 *  (the sheet shown when it has both). Without the part on any sheet: the label on the sheet shown, else the first. */
export function netNearPart(s: SchSet, net: Hit[] | undefined, part: Hit[] | undefined, page: number): Hit | undefined {
  if (!net?.length) return undefined
  const ref = part?.filter(h => net.some(n => n.page === h.page))
  const at = ref?.length ? bestHit(ref, page)! : null
  if (!at) return net.find(x => x.page === page) ?? net[0]
  const mid = (h: Hit) => { const w = s.pages[h.page].words[h.i]; return [(w[1] + w[3]) / 2, (w[2] + w[4]) / 2] }
  const [px, py] = mid(at), d = (h: Hit) => { const [x, y] = mid(h); return (x - px) ** 2 + (y - py) ** 2 }
  return net.filter(x => x.page === at.page).reduce((a, b) => d(b) < d(a) ? b : a)
}
export interface SchIndex {
  parts: Map<string, Hit[]>
  nets: Map<number, Hit[]>
  /** What the word at (page, i) links to on the board: part references and [net, exact]. */
  links(page: number, i: number): { parts: string[]; nets: [number, boolean][] }
  sheetsOf(h: Hit[] | undefined): number[]
}

/** The documented normalisation: case; leading _ / ! * ~ and a trailing *; an index written FC_0 or _CAS(3); GROUND for GND. */
export function norm(name: string): string {
  let n = name.toUpperCase().replace(/^[_/!*~]+/, '').replace(/\*+$/, '')
  n = n.replace(/\((\d+)\)$/, '$1').replace(/_(\d+)$/, '$1')
  return n === 'GROUND' ? 'GND' : n
}

/** A bus label such as D(31:0) or _CIPL(0:2): its normalised base and index range. */
export function bus(word: string): { base: string; lo: number; hi: number } | null {
  const m = /^[_/!*~]?([A-Za-z][A-Za-z0-9_]*?)_?[(<[](\d+)(?::|\.\.)(\d+)[)>\]]$/.exec(word)
  if (!m) return null
  const a = +m[2], b = +m[3]
  return { base: norm(m[1]), lo: Math.min(a, b), hi: Math.max(a, b) }
}

/** Names a tool made up, which say nothing about the schematic. */
const generated = (n: string) => /^(N\$|Net-\(|unconnected-)/i.test(n) || /^\d+$/.test(n)

/** netParts: the part references on each signal. A signal's name on a sheet is exact only when one of those parts is on the
 *  same sheet: a word like DIR or OE is also a pin name inside a chip's symbol, and that says nothing about the board's signal. */
export function indexSet(s: SchSet, nets: string[], refs: string[], netParts: string[][], sameRev: boolean): SchIndex {
  const exactNet = new Map<string, number[]>(), normNet = new Map<string, number[]>(), refSet = new Set(refs)
  const add = (m: Map<string, number[]>, k: string, v: number) => { const a = m.get(k); if (a) a.push(v); else m.set(k, [v]) }
  nets.forEach((n, i) => { if (!generated(n)) { add(exactNet, n, i); add(normNet, norm(n), i) } })
  // A bus label offers the board's signals named base + index within its range.
  const byBase = new Map<string, [number, number][]>()
  nets.forEach((n, i) => { if (generated(n)) return; const m = /^(.*?)(\d+)$/.exec(norm(n)); if (m) { const a = byBase.get(m[1]); const e: [number, number] = [+m[2], i]; if (a) a.push(e); else byBase.set(m[1], [e]) } })

  const parts = new Map<string, Hit[]>(), netHits = new Map<number, Hit[]>(), wordLinks = new Map<string, { parts: string[]; nets: [number, boolean][] }>()
  const push = <K>(m: Map<K, Hit[]>, k: K, h: Hit) => { const a = m.get(k); if (a) a.push(h); else m.set(k, [h]) }
  const onPage = s.pages.map(pg => new Set(pg.words.map(w => w[0])))
  const partNear = (n: number, page: number) => (netParts[n] ?? []).some(r => onPage[page].has(r))
  s.pages.forEach((pg, page) => pg.words.forEach(([t], i) => {
    if (generated(t)) return
    const lp: string[] = [], ln: [number, boolean][] = []
    if (refSet.has(t)) {
      const exact = sameRev && !normNet.has(norm(t))   // D12 the diode or D12 the data line: can't tell from text
      push(parts, t, { page, i, exact, alone: standsAlone(pg.words, i) }); lp.push(t)
    }
    const ex = exactNet.get(t)
    const found = new Map<number, boolean>()
    for (const n of ex ?? []) found.set(n, sameRev && !refSet.has(t) && partNear(n, page))   // a word that is also a part reference: can't tell which
    for (const n of normNet.get(norm(t)) ?? []) if (!found.has(n)) found.set(n, false)
    const b = bus(t)
    if (b) for (const [k, n] of byBase.get(b.base) ?? []) if (k >= b.lo && k <= b.hi && !found.has(n)) found.set(n, false)
    for (const [n, exact] of [...found].sort((x, y) => x[0] - y[0])) { push(netHits, n, { page, i, exact }); ln.push([n, exact]) }
    if (lp.length || ln.length) wordLinks.set(page + ':' + i, { parts: lp, nets: ln })
  }))
  return {
    parts, nets: netHits,
    links: (page, i) => wordLinks.get(page + ':' + i) ?? { parts: [], nets: [] },
    sheetsOf: h => [...new Set((h ?? []).map(x => x.page))].sort((a, b) => a - b),
  }
}

/** Every word on every sheet that contains q (case ignored), by sheet, then in reading order: [page, word]. */
export function findText(s: SchSet, q: string): [number, number][] {
  const t = q.trim().toLowerCase(), out: [number, number][] = []
  if (!t) return out
  s.pages.forEach((pg, p) => {
    const hits = pg.words.flatMap((w, i) => w[0].toLowerCase().includes(t) ? [i] : [])
    const line = (w: Word) => Math.round(w[2] / Math.max(2, (w[4] - w[2]) * 0.8))   // words on one line share a row
    hits.sort((a, b) => line(pg.words[a]) - line(pg.words[b]) || pg.words[a][1] - pg.words[b][1])
    for (const i of hits) out.push([p, i])
  })
  return out
}
