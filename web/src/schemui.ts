import { el, link, revisionNote } from './panel'
import { seen } from './pcb'
import { base as pal, pal as board } from './theme'
import { bestHit, findText, netNearPart, indexSet, type Hit, type SchIndex, type SchMeta, type SchSet, type Word } from './schem'
import { WheelZoom } from './view'
import { SCH_DARK, schDark, setSchDark } from './schdark'

/** What the schematic pane needs from the rest of the app. */
export interface SchHost {
  netName(n: number): string
  onPart(ref: string): void
  onNet(n: number): void
  say(t: string): void
  /** The sheet changed, so the link can follow. */
  onSheet(): void
}
/** How a board relates to its schematic (from board.yaml). */
export interface SchLink { set: string; same_revision: boolean; note?: string }
interface PdfDoc { numPages: number; getPage(n: number): Promise<PdfPage>; destroy(): Promise<void> }
interface PdfPage { getViewport(o: { scale: number; offsetX?: number; offsetY?: number }): { width: number; height: number }; render(o: { canvas: HTMLCanvasElement; viewport: unknown }): { promise: Promise<void>; cancel(): void } }
interface PdfLib { getDocument(o: object): { promise: Promise<PdfDoc> }; GlobalWorkerOptions: { workerSrc: string } }

export const SITE = 'https://amigainfo.com/'
const url = (p: string) => new URL(p, document.baseURI).href
let lib: Promise<PdfLib> | null = null
/** pdf.js is fetched the first time a sheet is drawn, so the board view never waits for it. */
function pdfjs(): Promise<PdfLib> {
  lib ??= (import(/* @vite-ignore */ url('pdfjs/pdf.min.mjs')) as Promise<PdfLib>).then(l => { l.GlobalWorkerOptions.workerSrc = url('pdfjs/pdf.worker.min.mjs'); return l })
  lib.catch(() => { lib = null })   // a failed load may be tried again later, not served from a cache of the failure
  return lib
}
async function json<T>(p: string): Promise<T> { const r = await fetch(p); if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json() as Promise<T> }

export class SchUI {
  readonly pane: HTMLElement
  open = false
  sets: SchMeta[] = []
  meta: SchMeta | null = null
  set: SchSet | null = null
  ix: SchIndex | null = null
  link: SchLink | null = null
  page = 0
  part: string | null = null
  nets: { n: number; c: string }[] = []
  /** Screen = PDF point * k + offset, in CSS pixels. */
  k = 1; ox = 0; oy = 0; W = 0; H = 0
  private cv: HTMLCanvasElement; private cx: CanvasRenderingContext2D; private tip: HTMLElement
  private doc: Promise<PdfDoc> | null = null; private docFor = ''; private pg: PdfPage | null = null
  private low: { c: HTMLCanvasElement; page: number; set: string } | null = null
  private hi: { c: HTMLCanvasElement; k: number; ox: number; oy: number; page: number } | null = null
  private gen = 0; private hiT = 0; private raf = 0; private hot: number | null = null
  private flash: { i: number; t: number } | null = null
  /** A spot to ring (a pin on the sheet, from the panel), in PDF points: stays until another sheet or spot is shown. */
  private spot: { page: number; x: number; y: number; t: number } | null = null
  private wz = new WheelZoom()
  private board: { nets: string[]; refs: string[]; netParts: string[][] } | null = null
  /** Each useBoard/useSet call gets a number; a slower, older load never lands over a newer one. */
  private req = 0
  /** A sheet asked for before its set was loaded (from a link). */
  private pending: number | null = null
  /** The set whose drawing failed: not tried again until Retry. */
  private failed: string | null = null
  /** In a schematic on its own, the search hit last shown stays marked. */
  private keep: { page: number; i: number } | null = null
  private refit = false
  /** Find on the sheets: what was asked, in which set, the matches and which one is shown. */
  private fq = ''
  private fset: SchSet | null = null
  private finds: [number, number][] = []
  private fi = -1
  error = ''
  /** Dark sheet: the page light on dark (schdark.ts), the highlights over it unchanged. */
  dark = false

  constructor(private h: SchHost, readonly offline: boolean) {
    const $ = (i: string) => document.getElementById(i)!
    this.pane = $('sp'); this.cv = $('sc') as HTMLCanvasElement; this.cx = this.cv.getContext('2d')!; this.tip = $('stip')
    ;($('shs') as HTMLSelectElement).onchange = e => this.show(+(e.target as HTMLSelectElement).value)
    $('spprev').onclick = () => this.show(this.page - 1); $('spnext').onclick = () => this.show(this.page + 1)
    $('szin').onclick = () => this.zoomAt(this.W / 2, this.H / 2, 1.4); $('szout').onclick = () => this.zoomAt(this.W / 2, this.H / 2, 1 / 1.4)
    $('szfit').onclick = () => this.fit()
    const fin = $('sfind') as HTMLInputElement
    fin.oninput = () => this.find(fin.value, 0)
    fin.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); this.find(fin.value, e.shiftKey ? -1 : 1) } else if (e.key === 'Escape' && fin.value) { e.preventDefault(); e.stopPropagation(); fin.value = ''; this.find('', 0) } }
    $('sfp').onclick = () => this.find(fin.value, -1); $('sfn').onclick = () => this.find(fin.value, 1)
    const store = () => { try { return localStorage } catch { return null } }, db = $('spdark')
    const setDark = (on: boolean) => { this.dark = on; db.setAttribute('aria-pressed', String(on)); this.draw() }
    setDark(schDark(store()))
    db.onclick = () => { setDark(!this.dark); setSchDark(store(), this.dark); this.h.say(this.dark ? 'Dark sheet on.' : 'Dark sheet off.') }
    this.input()
    new ResizeObserver(() => this.size()).observe($('spv'))
  }

  async loadIndex() {
    if (this.offline || this.sets.length) return
    try { this.sets = await json<SchMeta[]>('data/sch/index.json') } catch { this.sets = [] }
  }
  /** The board on screen, or none for a schematic on its own. Loads the set's word index (not the drawing) so the panel can list sheets. */
  /** Returns true when a sheet asked for by a link was shown, so the caller doesn't move away from it. */
  async useBoard(link: SchLink | null, nets: string[] | null, refs: string[] | null, netParts: string[][] | null): Promise<boolean> {
    const my = ++this.req
    this.link = link; this.board = nets && refs && netParts ? { nets, refs, netParts } : null
    this.part = null; this.nets = []; this.ix = null; this.keep = null
    const id = link?.set
    if (!id || this.offline) { this.meta = this.set = null; this.pending = null; this.paint(); return false }
    return this.loadSet(id, my)
  }
  /** A schematic on its own; `sheet` (0-based) is shown once the set has loaded, never on the set being left. */
  async useSet(id: string, sheet?: number): Promise<boolean> {
    const my = ++this.req; this.link = null; this.board = null; this.ix = null; this.keep = null
    this.pending = sheet ?? null   // a sheet asked for by an earlier switch that was overtaken does not carry over
    return this.loadSet(id, my)
  }
  private async loadSet(id: string, my: number): Promise<boolean> {
    this.error = ''
    await this.loadIndex()
    if (my !== this.req) return false
    this.meta = this.sets.find(s => s.id === id) ?? null
    if (!this.meta) { this.set = null; this.error = `The schematic ${id} is not on this site.`; this.paint(); return false }
    if (this.set?.id !== id) {
      this.set = null; this.low = this.hi = null; this.hot = null; this.flash = null
      ++this.gen; this.pg = null; this.task?.cancel(); this.task = null   // a sheet still being drawn for the set being left is dropped
      let got: SchSet
      try { got = await json<SchSet>(`data/sch/${encodeURIComponent(id)}.json`) }
      catch (e) { if (my === this.req) { this.error = `Could not load the schematic ${this.meta.title} (${(e as Error).message}).`; this.paint() } return false }
      if (my !== this.req) return false
      this.set = got; this.page = 0; this.refit = true   // the last set's zoom means nothing on this one's sheets
    }
    if (this.board && this.link) this.ix = indexSet(this.set!, this.board.nets, this.board.refs, this.board.netParts, this.link.same_revision)
    this.paint()
    const p = this.pending; this.pending = null
    if (p != null) { this.show(p); return true }
    return false
  }
  /** Try drawing again after a failure. */
  retry() { this.failed = null; this.error = ''; this.docFor = ''; this.doc = null; this.paint() }

  /** Sheets (0-based) holding a part, or a signal's labels. */
  partSheets(ref: string) { return this.ix ? this.ix.sheetsOf(this.ix.parts.get(ref)) : [] }
  netSheets(n: number) { return this.ix ? this.ix.sheetsOf(this.ix.nets.get(n)) : [] }
  exactOn(hits: Hit[] | undefined, page: number) { return (hits ?? []).some(h => h.page === page && h.exact) }

  setOpen(on: boolean) {
    this.open = on; this.pane.hidden = !on
    document.body.classList.toggle('schon', on)
    if (on) { this.size(); this.paint() } else this.tip.style.display = 'none'
  }
  /** What to highlight: the open part's reference and the shown signals' labels. */
  highlight(part: string | null, nets: { n: number; c: string }[]) {
    this.part = part; this.nets = nets.map(s => ({ ...s })); this.syncPicker(); this.draw()
  }
  /** Go to the first sheet with the part and centre its reference. */
  reveal(ref: string) {
    const on = bestHit(this.ix?.parts.get(ref), this.page); if (!on) return false   // the chip's own label, not "U176 POWER"
    this.show(on.page, on.i); return true
  }
  /** Show a signal's label; from a pin, the one by that pin's part (kavanoz's report, 17 December 2026). */
  revealNet(n: number, ref?: string) {
    if (!this.set) return false
    const on = netNearPart(this.set, this.ix?.nets.get(n), ref ? this.ix?.parts.get(ref) : undefined, this.page); if (!on) return false
    this.show(on.page, on.i); return true
  }

  /** Show a sheet (0-based) centred on a spot in PDF points (a pin's stub end), and ring it. */
  showAt(page: number, x: number, y: number) {
    this.show(page)
    if (!this.set) return
    this.k = Math.max(this.k, this.fitK() * 3); this.ox = this.W / 2 - x * this.k; this.oy = this.H / 2 - y * this.k
    this.spot = { page: this.page, x, y, t: performance.now() }
    this.schedule(); this.draw()
  }
  /** Show a sheet (0-based); with a word, centre it and flash it. */
  show(page: number, word?: number) {
    if (!this.set) { this.pending = page; return }
    page = Math.max(0, Math.min(this.set.pages.length - 1, page))
    const changed = page !== this.page || !this.low || this.low.page !== page
    this.page = page; this.hi = null; this.tip.style.display = 'none'; this.hot = null; this.flash = null; this.spot = null
    if (this.keep && this.keep.page !== page) this.keep = null
    if (changed || word == null) this.fit()
    if (word != null) {
      const w = this.set.pages[page].words[word], cx = (w[1] + w[3]) / 2, cy = (w[2] + w[4]) / 2
      this.k = Math.max(this.k, this.fitK() * 3); this.ox = this.W / 2 - cx * this.k; this.oy = this.H / 2 - cy * this.k
      this.flash = { i: word, t: performance.now() }
    }
    this.syncPicker(); this.h.say(`${this.set.title}, sheet ${page + 1} of ${this.set.pages.length}.`)
    if (changed) this.renderLow(); else this.schedule()
    this.draw(); this.h.onSheet()
  }
  /** The sheet's zoom, the spot in the middle and the text looked for; and putting them back (after a refresh). */
  where() { return this.set && this.k ? { k: this.k, x: (this.W / 2 - this.ox) / this.k, y: (this.H / 2 - this.oy) / this.k, find: (document.getElementById('sfind') as HTMLInputElement).value } : undefined }
  goBack(v: { k: number; x: number; y: number; find: string }) {
    if (!this.set || !this.open) return
    this.size()
    const page = this.page; if (v.find) { (document.getElementById('sfind') as HTMLInputElement).value = v.find; this.find(v.find, 0); this.show(page) }
    this.wz.clear(); this.refit = false; this.k = v.k; this.ox = this.W / 2 - v.x * v.k; this.oy = this.H / 2 - v.y * v.k
    this.schedule(); this.draw()
  }
  /** The whole sheet is on screen as Fit shows it. */
  private fitted() {
    const pg = this.set?.pages[this.page]
    return !!pg && this.W > 0 && Math.abs(this.k - this.fitK()) < 1e-6 && Math.abs(this.ox - (this.W - pg.w * this.k) / 2) < 1 && Math.abs(this.oy - (this.H - pg.h * this.k) / 2) < 1
  }
  private fitK() { const p = this.set!.pages[this.page]; return Math.min(this.W / p.w, this.H / p.h) * 0.96 }
  fit() {
    if (!this.set || !this.W) return
    if (!this.open) { this.refit = true; return }   // the pane's width is not known while it is hidden: fit when it opens
    this.refit = false
    const p = this.set.pages[this.page]; this.wz.clear()
    this.k = this.fitK(); this.ox = (this.W - p.w * this.k) / 2; this.oy = (this.H - p.h * this.k) / 2
    this.schedule(); this.draw()
  }
  zoomAt(x: number, y: number, f: number) {
    if (!this.set) return
    const n = Math.max(this.fitK() * 0.5, Math.min(40, this.k * f)); f = n / this.k
    this.ox = x - (x - this.ox) * f; this.oy = y - (y - this.oy) * f; this.k = n
    this.schedule(); this.draw()
  }

  // ---- the pane's chrome: title, sheet picker, banner, credit
  paint() {
    const $ = (i: string) => document.getElementById(i)!, ban = $('spban'), cr = $('spc'), t = $('spt')
    const sel = $('shs') as HTMLSelectElement
    ban.replaceChildren(); cr.replaceChildren(); sel.replaceChildren()
    if (this.offline) {
      t.textContent = 'Schematics'
      const a = link('Amiga Board View', SITE); a.onclick = () => { a.href = SITE + location.hash }   // the link follows what is on screen when it is clicked
      const p = el('p', 'm'); p.append('The schematics are too large for this offline file. They are on the website: ', a, '.')
      ban.append(p); this.blank(); return
    }
    if (!this.meta || !this.set) {
      t.textContent = 'Schematic'
      ban.append(el('p', 'm' + (this.error ? ' notice' : ''), this.error || (this.link === null && this.board ? 'No schematic is linked to this board yet.' : 'Loading…')))
      this.blank(); return
    }
    t.textContent = this.meta.title
    if (this.error) {
      const p = el('p', 'notice', this.error + ' '), b = el('button', 'btn btn-sm', 'Try again'); b.onclick = () => this.retry(); p.append(b); ban.append(p)
    }
    const rn = revisionNote(this.link); if (rn) ban.append(el('p', 'notice', rn + ' Every highlight is only a possible match.'))
    cr.append(el('span', 'lg', 'Schematic '), this.meta.title, ' from ', link(this.meta.credit, this.meta.credit_url), ', ', link(this.meta.licence, this.meta.licence_url),
      el('span', 'lg', ' (as stated on its schematics page)'), ', shown unchanged. ', link('Original PDF', this.meta.pdf_url), '.')
    if (this.ix) cr.append(' ', el('span', 'lg', 'Solid mark: the same name. '), 'Dashed: only a possible match; check it.')
    this.syncPicker(); this.size()
    if (this.open && !this.failed && (!this.low || this.low.page !== this.page)) this.renderLow()
  }
  private blank() { this.low = this.hi = null; this.draw() }
  private syncPicker() {
    const sel = document.getElementById('shs') as HTMLSelectElement
    if (!this.set) return
    const marks = new Set<number>()
    if (this.ix) {
      for (const p of this.partSheets(this.part ?? '')) marks.add(p)
      for (const s of this.nets) for (const p of this.netSheets(s.n)) marks.add(p)
    }
    if (sel.options.length !== this.set.pages.length) sel.replaceChildren(...this.set.pages.map((_, i) => new Option('', String(i))))
    this.set.pages.forEach((_, i) => { sel.options[i].text = `Sheet ${i + 1} of ${this.set!.pages.length}${marks.has(i) ? '  ●' : ''}` })
    sel.value = String(this.page)
    ;(document.getElementById('spprev') as HTMLButtonElement).disabled = this.page === 0
    ;(document.getElementById('spnext') as HTMLButtonElement).disabled = this.page === this.set.pages.length - 1
  }

  // ---- drawing: a whole-page picture for moving around, and a sharp one of what is on screen once the view settles
  /** Reads the pane's size. A resize keeps the spot in the middle and the zoom; `fitTo` (the divider dragged) fits the sheet to the new width instead. */
  size(fitTo = false) {
    const r = document.getElementById('spv')!.getBoundingClientRect(), d = devicePixelRatio || 1
    if (!r.width) return
    const oW = this.W, oH = this.H, first = !oW, resized = !first && (Math.abs(r.width - oW) >= 1 || Math.abs(r.height - oH) >= 1)
    const whole = resized && this.fitted()   // the whole sheet was on screen: it stays the whole sheet
    this.W = r.width; this.H = r.height; this.cv.width = r.width * d; this.cv.height = r.height * d
    if ((first || this.refit || whole || fitTo && resized) && this.set) { this.refit = false; this.fit() }
    else if (resized && this.set) { this.ox += (this.W - oW) / 2; this.oy += (this.H - oH) / 2 }   // the pane got narrower or wider (the side panel opened, say): the same spot stays in the middle at the same zoom, so what a click just showed is not lost
    this.schedule(); this.draw()
  }
  private async getPage(): Promise<PdfPage | null> {
    if (!this.meta || this.offline) return null
    const id = this.meta.id
    if (this.failed === id) return null
    if (this.docFor !== id) {   // one load per set, shared by every draw that asks while it is under way
      const old = this.doc; this.docFor = id
      this.doc = pdfjs().then(L => L.getDocument({ url: url(`data/sch/${encodeURIComponent(id)}.pdf`), standardFontDataUrl: url('pdfjs/standard_fonts/') }).promise)
      old?.then(d => { if (typeof d?.destroy === 'function') d.destroy() }, () => {})   // the old set's document is no longer needed
    }
    const mine = this.doc!
    try { const d = await mine; return this.doc === mine ? d.getPage(this.page + 1) : null }
    catch (e) { if (this.doc === mine) { this.failed = id; this.docFor = ''; this.doc = null; this.error = `Could not draw the schematic (${(e as Error).message}).`; this.paint() } return null }
  }
  private async renderLow() {
    const g = ++this.gen, page = this.page, set = this.meta?.id ?? ''
    const pg = await this.getPage(); if (!pg || g !== this.gen || set !== this.meta?.id) return
    this.pg = pg
    const v1 = pg.getViewport({ scale: 1 }), s = Math.min(3, 2400 / Math.max(v1.width, v1.height))
    const vp = pg.getViewport({ scale: s }), c = document.createElement('canvas')
    c.width = Math.ceil(vp.width); c.height = Math.ceil(vp.height)
    try { await pg.render({ canvas: c, viewport: vp }).promise } catch { return }
    if (g !== this.gen || set !== this.meta?.id) return
    this.low = { c, page, set }; this.draw(); this.schedule()
  }
  private schedule() { clearTimeout(this.hiT); this.hiT = window.setTimeout(() => this.renderHi(), 160) }
  private task: { cancel(): void } | null = null
  private async renderHi() {
    const pg = this.pg, low = this.low, d = devicePixelRatio || 1
    if (!pg || !low || low.page !== this.page || !this.open) return
    const p = this.set!.pages[this.page]
    if (this.k * d <= low.c.width / p.w * 1.05) { this.hi = null; this.draw(); return }   // the page picture is sharp enough
    const k = this.k, ox = this.ox, oy = this.oy, page = this.page
    const vp = pg.getViewport({ scale: k * d, offsetX: ox * d, offsetY: oy * d }), c = document.createElement('canvas')
    c.width = Math.ceil(this.W * d); c.height = Math.ceil(this.H * d)
    this.task?.cancel()
    const t = pg.render({ canvas: c, viewport: vp }); this.task = t
    try { await t.promise } catch { return }
    if (this.task !== t) return
    this.task = null
    if (this.page === page) { this.hi = { c, k, ox, oy, page }; this.draw() }
  }
  draw() { if (!this.raf) this.raf = requestAnimationFrame(() => this.frame()) }
  private frame() {
    this.raf = 0
    const z = this.wz.step(16); if (z) { this.zoomAt(...z); this.draw() }
    const c = this.cx, d = devicePixelRatio || 1
    c.setTransform(d, 0, 0, d, 0, 0); c.fillStyle = pal.sch; c.fillRect(0, 0, this.W, this.H)
    if (!this.set || !this.low || this.low.page !== this.page) return
    const p = this.set.pages[this.page], k = this.k
    c.imageSmoothingEnabled = true
    const css = this.dark && typeof c.filter !== 'string'   // a browser without canvas filters: invert by difference with white (hues turn too)
    if (this.dark && !css) c.filter = SCH_DARK
    c.drawImage(this.low.c, this.ox, this.oy, p.w * k, p.h * k)
    const hi = this.hi
    if (hi && hi.page === this.page) { const f = k / hi.k; c.drawImage(hi.c, this.ox - hi.ox * f, this.oy - hi.oy * f, hi.c.width / d * f, hi.c.height / d * f) }
    c.filter = 'none'
    if (css) { c.globalCompositeOperation = 'difference'; c.fillStyle = '#fff'; c.fillRect(this.ox, this.oy, p.w * k, p.h * k); c.globalCompositeOperation = 'source-over' }
    this.drawMarks()
  }
  /** Find text on every sheet. d 0: the first match on or after the sheet shown; 1 or -1: the next or previous match. */
  find(q: string, d: 0 | 1 | -1) {
    if (!this.set) return
    const again = q === this.fq && this.fset === this.set
    if (!again) { this.fq = q; this.fset = this.set; this.finds = findText(this.set, q); this.fi = -1 }
    const n = this.finds.length
    if (n) {
      if (!again || this.fi < 0 || d === 0) { const j = this.finds.findIndex(([p]) => p >= this.page); this.fi = j < 0 ? 0 : j; if (again && d === -1) this.fi = (this.fi - 1 + n) % n }
      else this.fi = (this.fi + d + n) % n
      const [p, i] = this.finds[this.fi]; this.show(p, i)
    }
    const c = document.getElementById('sfc')!, t = q.trim()
    c.textContent = !t ? '' : n ? `${this.fi + 1} of ${n}` : 'Not found'; c.classList.toggle('none', !!t && !n)
    ;(document.getElementById('sfp') as HTMLButtonElement).disabled = (document.getElementById('sfn') as HTMLButtonElement).disabled = n < 2
    this.h.say(!t ? '' : n ? `${t}: match ${this.fi + 1} of ${n}, sheet ${this.finds[this.fi][0] + 1}.` : `${t} is not on these sheets.`)
    this.draw()
  }
  /** Highlights over the sheet, never in it: the part in the accent colour, each signal in its colour; possible ones dashed. */
  private drawMarks() {
    const c = this.cx, ix = this.ix, words = this.set!.pages[this.page].words
    const mark = (hs: Hit[] | undefined, col: string) => {
      for (const h of hs ?? []) {
        if (h.page !== this.page || !words[h.i]) continue
        const [x, y, w, hh] = this.box(words[h.i])
        c.globalAlpha = h.exact ? 0.33 : 0.16; c.fillStyle = col; c.fillRect(x, y, w, hh)
        c.globalAlpha = 1; c.strokeStyle = col; c.lineWidth = 2; c.setLineDash(h.exact ? [] : [4, 3]); c.strokeRect(x, y, w, hh)
      }
    }
    if (ix) {
      for (const s of this.nets) mark(ix.nets.get(s.n), board === pal ? s.c : seen(s.c, [this.dark ? '#1a1a1a' : '#ffffff'], 3))   // a colour chosen to show on the board has to show on the sheet too
      if (this.part) mark(ix.parts.get(this.part), pal.hot)
    }
    c.setLineDash([])
    if (this.fq.trim() && this.fset === this.set) {   // found text: every match on this sheet, the current one ringed
      for (const [k, [p, i]] of this.finds.entries()) {
        if (p !== this.page || !words[i]) continue
        const [x, y, w, hh] = this.box(words[i]); c.globalAlpha = 0.28; c.fillStyle = pal.sel[1]; c.fillRect(x, y, w, hh); c.globalAlpha = 1
        c.strokeStyle = k === this.fi ? pal.text : pal.sel[1]; c.lineWidth = k === this.fi ? 3 : 1.5; c.strokeRect(x - (k === this.fi ? 3 : 0), y - (k === this.fi ? 3 : 0), w + (k === this.fi ? 6 : 0), hh + (k === this.fi ? 6 : 0))
      }
    }
    if (this.keep && this.keep.page === this.page && words[this.keep.i]) { const [x, y, w, hh] = this.box(words[this.keep.i]); c.globalAlpha = 0.3; c.fillStyle = pal.hot; c.fillRect(x, y, w, hh); c.globalAlpha = 1; c.strokeStyle = pal.hot; c.lineWidth = 2; c.strokeRect(x, y, w, hh) }
    if (this.hot != null && words[this.hot]) { const [x, y, w, hh] = this.box(words[this.hot]); c.strokeStyle = pal.text; c.lineWidth = 1.5; c.strokeRect(x - 1, y - 1, w + 2, hh + 2) }
    if (this.spot && this.spot.page === this.page) {   // a ring round the pin, pulsing for a moment so the eye finds it
      const k = this.k, X = this.spot.x * k + this.ox, Y = this.spot.y * k + this.oy, a = (performance.now() - this.spot.t) / 1200
      c.strokeStyle = pal.hot; c.lineWidth = 3; c.beginPath(); c.arc(X, Y, Math.max(8, 6 * k) + (a < 1 ? (1 - a) * 24 : 0), 0, Math.PI * 2); c.stroke()
      if (a < 1) this.draw()
    }
    if (this.flash) {
      const a = 1 - (performance.now() - this.flash.t) / 1200
      if (a <= 0 || !words[this.flash.i]) this.flash = null
      else { const [x, y, w, hh] = this.box(words[this.flash.i]); c.globalAlpha = a; c.strokeStyle = pal.hot; c.lineWidth = 3; c.strokeRect(x - 6, y - 6, w + 12, hh + 12); c.globalAlpha = 1; this.draw() }
    }
  }
  /** A word's box on screen, a little larger than the text so it reads as a mark. */
  box(w: Word): [number, number, number, number] {
    const m = 1.5, k = this.k
    return [(w[1] - m) * k + this.ox, (w[2] - m) * k + this.oy, (w[3] - w[1] + 2 * m) * k, (w[4] - w[2] + 2 * m) * k]
  }
  /** The linked word under a point, if any. */
  wordAt(x: number, y: number): number | null {
    if (!this.set || !this.ix) return null
    const words = this.set.pages[this.page].words, tol = 3
    for (let i = 0; i < words.length; i++) {
      const [bx, by, bw, bh] = this.box(words[i])
      if (x >= bx - tol && x <= bx + bw + tol && y >= by - tol && y <= by + bh + tol) {
        const l = this.ix.links(this.page, i); if (l.parts.length || l.nets.length) return i
      }
    }
    return null
  }

  // ---- pointer: drag pans, wheel and pinch zoom, a click on a linked word goes to the board
  private input() {
    const cv = this.cv, pt = new Map<number, [number, number]>(); let mv = 0, pd = 0
    const pos = (e: PointerEvent | WheelEvent): [number, number] => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] }
    cv.onpointerdown = e => { cv.setPointerCapture(e.pointerId); pt.set(e.pointerId, pos(e)); if (pt.size === 1) mv = 0; pd = 0 }
    cv.onpointermove = e => {
      const p = pos(e), o = pt.get(e.pointerId)
      if (!o) { if (!this.tip.classList.contains('card')) this.hover(p, false); return }
      pt.set(e.pointerId, p)
      if (pt.size === 2) { const [a, b] = [...pt.values()], dd = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pd) { this.wz.clear(); this.zoomAt((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, dd / pd) } pd = dd; mv = 99 }
      else { mv += Math.abs(p[0] - o[0]) + Math.abs(p[1] - o[1]); if (mv > 4) { this.ox += p[0] - o[0]; this.oy += p[1] - o[1]; this.tip.style.display = 'none'; this.schedule(); this.draw() } }
    }
    cv.onpointerup = e => {
      if (pt.delete(e.pointerId) && mv <= 4 && !pt.size) this.click(pos(e), e.pointerType === 'touch')
      pd = 0
    }
    cv.onpointercancel = e => { pt.delete(e.pointerId) }
    cv.onpointerleave = e => { if (e.pointerType !== 'touch' && !this.tip.classList.contains('card')) { this.tip.style.display = 'none'; if (this.hot != null) { this.hot = null; this.draw() } } }
    cv.addEventListener('wheel', e => { e.preventDefault(); const f = this.wz.add(...pos(e), e.deltaY, e.deltaMode, e.ctrlKey, this.H); if (f) this.zoomAt(...pos(e), f); else this.draw() }, { passive: false })
    cv.addEventListener('keydown', e => {
      const m: Record<string, [number, number]> = { ArrowLeft: [80, 0], ArrowRight: [-80, 0], ArrowUp: [0, 80], ArrowDown: [0, -80] }
      if (m[e.key]) { e.preventDefault(); this.ox += m[e.key][0]; this.oy += m[e.key][1]; this.schedule(); this.draw() }
      else if (e.key === 'PageDown') { e.preventDefault(); this.show(this.page + 1) }
      else if (e.key === 'PageUp') { e.preventDefault(); this.show(this.page - 1) }
    })
  }
  /** What a word links to, in words: part references, then signals, possible ones marked. */
  private describe(i: number, card: boolean) {
    const l = this.ix!.links(this.page, i), w = this.set!.pages[this.page].words[i][0]
    const items: (HTMLElement)[] = [el('b', '', w)]
    const pr = (exact: boolean) => exact ? '' : ' (possible)'
    const partHits = (ref: string) => this.ix!.parts.get(ref)?.find(h => h.page === this.page && h.i === i)
    for (const r of l.parts) {
      const ex = !!partHits(r)?.exact
      if (card) { const b = el('button', 'btn btn-sm', `Open part ${r}${pr(ex)}`); b.onclick = () => { this.tip.style.display = 'none'; this.h.onPart(r) }; items.push(b) }
      else items.push(el('div', '', `Part ${r} on the board${pr(ex)}`))
    }
    for (const [n, ex] of l.nets.slice(0, card ? 12 : 6)) {
      if (card) { const b = el('button', 'btn btn-sm', `Follow signal ${this.h.netName(n)}${pr(ex)}`); b.onclick = () => { this.tip.style.display = 'none'; this.h.onNet(n) }; items.push(b) }
      else items.push(el('div', '', `Signal ${this.h.netName(n)}${pr(ex)}`))
    }
    if (l.nets.length > (card ? 12 : 6)) items.push(el('div', 'm', `and ${l.nets.length - (card ? 12 : 6)} more`))
    if (!card) items.push(el('div', 'm', 'Click to go there on the board.'))
    return items
  }
  private place(p: [number, number], card: boolean) {
    const t = this.tip
    t.classList.toggle('card', card); t.style.display = 'block'
    t.style.left = Math.max(6, Math.min(p[0] + 14, this.W - t.offsetWidth - 6)) + 'px'
    t.style.top = Math.max(6, Math.min(p[1] + 14, this.H - t.offsetHeight - 6)) + 'px'
  }
  private hover(p: [number, number], _touch: boolean) {
    const i = this.wordAt(...p)
    if (i !== this.hot) { this.hot = i; this.draw() }
    this.cv.style.cursor = i != null ? 'pointer' : ''
    if (i == null) { this.tip.style.display = 'none'; return }
    this.tip.replaceChildren(...this.describe(i, false)); this.place(p, false)
  }
  /** One exact target: go. Anything else (several, or only possible): a card to choose from, so nothing is picked for you. */
  click(p: [number, number], touch: boolean) {
    const i = this.wordAt(...p)
    if (i == null) { this.tip.style.display = 'none'; this.tip.classList.remove('card'); return }
    const l = this.ix!.links(this.page, i), one = l.parts.length + l.nets.length === 1
    const exact = one && (l.parts.length ? !!this.ix!.parts.get(l.parts[0])?.find(h => h.page === this.page && h.i === i)?.exact : l.nets[0][1])
    if (one && exact && !touch) { this.tip.style.display = 'none'; return l.parts.length ? this.h.onPart(l.parts[0]) : this.h.onNet(l.nets[0][0]) }
    this.tip.replaceChildren(...this.describe(i, true)); this.place(p, true)
    this.tip.querySelector('button')?.focus()
  }

  /** For a schematic on its own: search its text, every hit a row that shows the word on its sheet. */
  renderSearch(out: HTMLElement, q: string) {
    out.replaceChildren()
    if (!this.set || !this.meta) { out.append(el('p', 'm' + (this.error ? ' notice' : ''), this.error || 'Loading…')); return }
    out.append(el('h2', '', this.meta.title), el('p', 'm', `${this.set.pages.length} sheets. No board layout is open for this machine yet, so this is the schematic on its own. Search finds any text on the sheets: a part (U152), a chip (Gary), a signal (_KBRST).`))
    const t = q.trim().toLowerCase(); if (!t) return
    const hits: [number, number][] = []
    this.set.pages.forEach((pg, p) => pg.words.forEach((w, i) => { if (w[0].toLowerCase().includes(t)) hits.push([p, i]) }))
    out.append(el('h2', '', `Found (${hits.length})`))
    for (const [p, i] of hits.slice(0, 200)) {
      const r = el('button', 'r'); r.append(el('span', '', this.set.pages[p].words[i][0]), el('span', '', 'sheet ' + (p + 1)))
      r.onclick = () => { this.keep = { page: p, i }; this.show(p, i) }; out.append(r)
    }
    if (hits.length > 200) out.append(el('p', 'm', 'Showing the first 200. Type more to narrow it down.'))
  }
  /** The test hook: where things are. */
  state() {
    const words = this.set?.pages[this.page]?.words ?? []
    const marks: { text: string; exact: boolean; box: number[]; kind: string }[] = []
    const add = (hs: Hit[] | undefined, kind: string) => { for (const h of hs ?? []) if (h.page === this.page) marks.push({ text: words[h.i][0], exact: h.exact, box: this.box(words[h.i]), kind }) }
    if (this.ix) { if (this.part) add(this.ix.parts.get(this.part), 'part'); for (const s of this.nets) add(this.ix.nets.get(s.n), 'net:' + s.n) }
    return { dark: this.dark, at: [this.k, this.ox, this.oy], find: { n: this.finds.length, i: this.fi, here: this.finds.filter(([p]) => p === this.page).length }, open: this.open, fitted: this.fitted(), set: this.meta?.id ?? null, page: this.page, drawn: !!this.low && this.low.page === this.page, drawnSet: this.low?.set ?? null, sharp: !!this.hi, marks, error: this.error,
      spot: this.spot ? { page: this.spot.page, x: this.spot.x, y: this.spot.y, dx: this.spot.x * this.k + this.ox - this.W / 2, dy: this.spot.y * this.k + this.oy - this.H / 2 } : null }
  }
}
