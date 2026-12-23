import { centreOn, fromMini, miniFit, miniRect, seenBox, seenShare, wantMinimap, type MiniFit } from './minimap'
import type { Box, Model } from './model'
import { paths } from './render'
import { pal } from './theme'
import type { Viewport } from './view'

/** The minimap's height in CSS pixels: from the board's shape at the panel's width, within these. */
export const MIN_H = 90, MAX_H = 170

export interface MinimapHost {
  model(): Model | null
  view: Viewport
  /** The part of the board view the open panel leaves free, in CSS pixels. */
  free(): [number, number]
  /** Whether the minimap may show at all: the user's switch, the 2D view, a board open, the panel open. */
  allowed(): boolean
  /** The view moved: redraw. */
  moved(): void
}

/** The minimap at the top of the details panel (never over the board): the whole board, drawn once per board, side,
 *  theme and size into a bitmap, and the part on screen as a rectangle on it, redrawn with every board frame. A click
 *  or drag in it moves the view there, at the same zoom. */
export class Minimap {
  private cv: HTMLCanvasElement; private bmp = document.createElement('canvas'); private key: unknown[] = []
  private w = 0; private h = 0; private fit: MiniFit | null = null; private seen: Box | null = null
  shown = false

  constructor(private wrap: HTMLElement, private h_: MinimapHost) {
    this.cv = wrap.querySelector('canvas')!
    new ResizeObserver(() => { this.w = this.cv.clientWidth; this.h = this.cv.clientHeight; if (this.shown) h_.moved() }).observe(this.cv)
    const go = (e: PointerEvent) => {
      const m = h_.model(); if (!m || !this.fit) return
      const r = this.cv.getBoundingClientRect(), [x, y] = fromMini(this.fit, e.clientX - r.left, e.clientY - r.top)
      const [w, h] = h_.free(); centreOn(h_.view, x, y, w, h, m.box); h_.moved()
    }
    this.cv.onpointerdown = e => { if (e.button) return; this.cv.setPointerCapture(e.pointerId); go(e) }
    this.cv.onpointermove = e => { if (this.cv.hasPointerCapture(e.pointerId)) go(e) }
  }

  /** Called after each board frame (and when the panel opens or closes, or 3D comes on). */
  update() {
    const m = this.h_.model(), v = this.h_.view, [fw, fh] = this.h_.free()
    let want = false
    if (m && this.h_.allowed()) { this.seen = seenBox(v, fw, fh); want = wantMinimap(seenShare(this.seen, m.box), this.shown) }
    if (want !== this.shown) { this.shown = want; this.wrap.hidden = !want }
    if (want && m) {   // as tall as the board's shape needs at the panel's width, within limits: tall boards get more room
      const cw = this.cv.clientWidth, bw = m.box[2] - m.box[0] || 1, bh = m.box[3] - m.box[1] || 1
      const ht = Math.round(Math.max(MIN_H, Math.min(MAX_H, (cw - 8) * bh / bw + 8))) + 'px'
      if (this.cv.style.height !== ht) this.cv.style.height = ht
      this.w = cw; this.h = this.cv.clientHeight
    }
    if (!want || !m || !this.w || !this.h) return
    const dpr = devicePixelRatio || 1, W = Math.round(this.w * dpr), H = Math.round(this.h * dpr)
    if (this.cv.width !== W || this.cv.height !== H) { this.cv.width = W; this.cv.height = H }
    this.fit = miniFit(m.box, this.w, this.h, v.side)
    const key = [m, v.side, pal, W, H, dpr]
    if (key.length !== this.key.length || key.some((x, i) => x !== this.key[i])) { this.paintBoard(m, this.fit, W, H, dpr); this.key = key }
    const cx = this.cv.getContext('2d')!
    cx.setTransform(1, 0, 0, 1, 0, 0); cx.clearRect(0, 0, W, H); cx.drawImage(this.bmp, 0, 0)
    const [x, y, w, h] = miniRect(this.fit, this.seen!, 6)
    cx.setTransform(dpr, 0, 0, dpr, 0, 0)
    cx.fillStyle = pal.hot; cx.globalAlpha = 0.18; cx.fillRect(x, y, w, h); cx.globalAlpha = 1
    cx.strokeStyle = pal.hot; cx.lineWidth = 2; cx.strokeRect(x, y, w, h)
  }

  /** The board, small: outline, the near side's copper and pads, and each part's box. Only when the board, side,
   *  theme or size changes. */
  private paintBoard(m: Model, f: MiniFit, W: number, H: number, dpr: number) {
    const P = paths(m), b = this.bmp, near = f.sx < 0 ? 1 : 0, px = 1 / f.s
    if (b.width !== W || b.height !== H) { b.width = W; b.height = H }
    const x = b.getContext('2d')!
    x.setTransform(1, 0, 0, 1, 0, 0); x.globalAlpha = 1; x.fillStyle = pal.bg; x.fillRect(0, 0, W, H)
    x.setTransform(dpr * f.s * f.sx, 0, 0, dpr * f.s, dpr * (f.x0 - f.sx * f.bx * f.s), dpr * (f.y0 - f.by * f.s))
    x.lineCap = x.lineJoin = 'round'
    x.fillStyle = pal.mask; x.globalAlpha = pal.board ? 1 : 0.35; x.fill(P.face, 'evenodd'); x.globalAlpha = 1
    x.strokeStyle = pal.edge; x.lineWidth = px; x.stroke(P.edge)
    x.fillStyle = pal.copper[near]; x.globalAlpha = 0.25; x.fill(P.pour[near])
    x.strokeStyle = pal.copper[near]; x.globalAlpha = 0.8
    for (const w in P.tracks[near]) { x.lineWidth = Math.max(+w, 0.6 * px); x.stroke(P.tracks[near][w]) }
    x.globalAlpha = 1; x.fillStyle = pal.padTh; x.fill(P.pads[2]); x.fillStyle = near ? pal.padBot : pal.padTop; x.fill(P.pads[near])
    x.strokeStyle = pal.silk; x.globalAlpha = 0.5; x.lineWidth = px
    for (const o of m.parts) if (o.side === near || o.th) x.strokeRect(o.bb[0], o.bb[1], o.bb[2] - o.bb[0], o.bb[3] - o.bb[1])
    x.globalAlpha = 1
  }

  /** For the browser tests: whether it shows, and the view rectangle and the board's corners in minimap pixels. */
  state() {
    const m = this.h_.model()
    if (!this.shown || !this.fit || !this.seen || !m) return { shown: this.shown }
    return { shown: true, rect: miniRect(this.fit, this.seen), w: this.w, h: this.h, fit: this.fit, seen: this.seen }
  }
}
