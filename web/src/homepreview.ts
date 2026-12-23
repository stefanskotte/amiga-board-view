/** The start page's preview column: a drawing of the board under the pointer or keyboard focus, what it is and where it
 *  comes from, and a link to open it. One signal is traced as it is drawn; the animation runs only while the start page
 *  shows, and with reduced motion it is drawn still. */
import { el, link } from './panel'
import { splitName } from './home'
import { caption, counts, drawBoard, drawTrace, labelFor, type Preview } from './preview'
import { base as pal } from './theme'
import type { BoardMeta } from './types'

const reduced = matchMedia('(prefers-reduced-motion: reduce)')

export class HomePreview {
  /** Animation frames drawn since the page loaded (for the tests). */
  frames = 0
  meta: BoardMeta | null = null
  p: Preview | null = null
  private active = false
  private raf = 0
  private base = document.createElement('canvas')
  private baseFor: Preview | null = null
  private cv: HTMLCanvasElement
  private name = el('b', 'hpn')
  private sub = el('span', 'hpsub')
  private num = el('span', 'hpnum')
  private trace = el('p', 'hptr')
  private src = el('p', 'hpsrc')
  private go = el('a', 'hpgo') as HTMLAnchorElement

  constructor(box: HTMLElement, private load: (id: string) => Promise<Preview>, private open: (id: string) => void) {
    this.cv = el('canvas', 'hpc') as HTMLCanvasElement
    this.cv.setAttribute('role', 'img')
    const fig = el('figure', 'hpfig'); fig.append(this.cv)
    const head = el('div', 'hphead'); head.append(this.name, this.sub, this.num)
    this.trace.setAttribute('aria-hidden', 'true')   // the drawing's label says the same
    box.replaceChildren(fig, head, this.trace, this.src, this.go)
    this.go.onclick = e => { if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || !this.meta) return; e.preventDefault(); this.open(this.meta.id) }
    addEventListener('resize', () => this.redraw())
    document.addEventListener('visibilitychange', () => this.kick())
    reduced.addEventListener('change', () => { this.redraw(); this.kick() })
  }

  /** Show a board: its name, source and link at once, the drawing when it has loaded (fetched once, then kept). */
  show(b: BoardMeta) {
    if (this.meta?.id === b.id) return
    this.meta = b; this.p = null
    const [nm, sub] = splitName(b.name)
    this.name.textContent = nm; this.sub.textContent = sub ? `(${sub})` : ''; this.num.textContent = ''; this.trace.replaceChildren()
    this.src.replaceChildren('Source: ', link(b.credit, b.source_url), ' · Licence: ', link(b.licence, b.licence_url))
    this.go.href = '#board=' + encodeURIComponent(b.id); this.go.textContent = `Open ${b.name} →`
    this.cv.setAttribute('aria-label', labelFor(b.name, null))
    for (const c of document.querySelectorAll<HTMLElement>('.hcard')) c.classList.toggle('hon', c.dataset.id === b.id)
    this.redraw()
    this.load(b.id).then(p => {
      if (this.meta !== b) return
      this.p = p; this.num.textContent = counts(p); this.cv.setAttribute('aria-label', labelFor(b.name, p))
      if (p.trace) {
        const sw = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); sw.setAttribute('viewBox', '0 0 22 8'); sw.setAttribute('class', 'hpsw')
        const ln = document.createElementNS('http://www.w3.org/2000/svg', 'path'); ln.setAttribute('d', 'M1 4h20'); sw.append(ln)
        this.trace.replaceChildren(sw, caption(p.trace))
      }
      this.redraw(); this.kick()
    }).catch(() => { if (this.meta === b) this.trace.textContent = 'No drawing of this board here.' })
  }

  /** The start page is showing: run the animation. */
  start() { this.active = true; this.redraw(); this.kick() }
  /** A board opened: stop drawing. */
  stop() { this.active = false; if (this.raf) cancelAnimationFrame(this.raf); this.raf = 0 }

  /** Draw again from scratch: another board, size or theme. */
  redraw() { this.trace.style.setProperty('--tc', pal.sel[0]); this.baseFor = null; this.frame(this.moving() ? performance.now() / 1000 : null) }

  state() { return { id: this.meta?.id ?? null, frames: this.frames, net: this.p?.trace?.net ?? null, loaded: !!this.p, running: !!this.raf } }

  private size() {
    const dpr = devicePixelRatio || 1, W = this.cv.clientWidth, H = this.cv.clientHeight
    const w = Math.round(W * dpr), h = Math.round(H * dpr)
    if (this.cv.width !== w || this.cv.height !== h) { this.cv.width = w; this.cv.height = h; this.baseFor = null }
    return { W, H, dpr }
  }
  private moving() { return this.active && !reduced.matches && !document.hidden && !!this.p?.trace && this.cv.clientWidth > 0 }
  private kick() { if (!this.raf && this.moving()) this.raf = requestAnimationFrame(this.tick) }
  private tick = (now: number) => {
    this.raf = 0
    if (!this.moving()) return
    this.frame(now / 1000); this.frames++
    this.raf = requestAnimationFrame(this.tick)
  }
  private frame(t: number | null) {
    const { W, H, dpr } = this.size(); if (!W || !H) return
    const cx = this.cv.getContext('2d')!, p = this.p
    if (!p) { cx.setTransform(1, 0, 0, 1, 0, 0); cx.fillStyle = pal.bg; cx.fillRect(0, 0, this.cv.width, this.cv.height); return }
    if (this.baseFor !== p) {   // the board itself is drawn once, then each frame lays the trace over it
      this.base.width = this.cv.width; this.base.height = this.cv.height
      drawBoard(this.base.getContext('2d')!, p, pal, W, H, dpr); this.baseFor = p
    }
    cx.setTransform(1, 0, 0, 1, 0, 0); cx.globalAlpha = 1; cx.drawImage(this.base, 0, 0)
    drawTrace(cx, p, pal, W, H, dpr, t)
  }
}
