/** Keeps a drawn layer (the silkscreen, exposed metal) as a bitmap while the board moves.
 *  Drawing the A4000's silkscreen takes about 35 ms a frame on a computer without a graphics card; while the board is
 *  panned or zoomed the layer drawn last is laid down moved and scaled instead, and once the view has been still for
 *  SETTLE ms it is drawn again exactly as without the cache. At rest nothing changes: the layer is drawn at the view's own
 *  transform, with no margin, and reused as it is for redraws that do not move the view (hover, selection). */

/** A canvas transform with no skew, in device pixels: x' = a x + e, y' = d y + f (a < 0: the bottom side, mirrored). */
export type Xf = [a: number, d: number, e: number, f: number]

/** How long the view must stay still before the layers are drawn crisply again. */
export const SETTLE = 160
/** The margin drawn round the canvas while moving, as a share of its width and height on each side, so a pan has room. */
export const MARGIN = 0.25
/** Further in than this the held bitmap is too coarse (fine print drawn at the old zoom would stay missing): draw it again. */
export const MAX_GROW = 2

/** What a held layer was drawn for. key: whatever else decides its pixels (the runs, the colour), compared item by item. */
export interface Held { key: readonly unknown[]; xf: Xf; mx: number; my: number; w: number; h: number }
export interface Want { key: readonly unknown[]; xf: Xf; w: number; h: number }
export type Plan = { do: 'none' } | { do: 'reuse' } | { do: 'blit'; s: number; x: number; y: number } | { do: 'draw'; mx: number; my: number }

const same = (a: readonly unknown[], b: readonly unknown[]) => a.length === b.length && a.every((x, i) => x === b[i])
const sameXf = (a: Xf, b: Xf) => a[0] === b[0] && a[1] === b[1] && a[2] === b[2] && a[3] === b[3]

/** What to do with one layer this frame. At rest: reuse a crisp layer drawn at this very transform, else draw it with no
 *  margin. Moving: lay the held layer down at scale s with its top left at x, y (canvas pixels) when it still covers the
 *  whole canvas, else draw it with a margin. */
export function plan(h: Held | null, w: Want, moving: boolean): Plan {
  if (!w.w || !w.h) return { do: 'none' }
  const ok = !!h && h.w === w.w && h.h === w.h && same(h.key, w.key)
  if (ok && !h!.mx && !h!.my && sameXf(h!.xf, w.xf)) return { do: 'reuse' }
  if (!moving) return { do: 'draw', mx: 0, my: 0 }
  if (ok) {
    const s = w.xf[0] / h!.xf[0], x = w.xf[2] - s * (h!.xf[2] + h!.mx), y = w.xf[3] - s * (h!.xf[3] + h!.my)
    const covers = x <= 0 && y <= 0 && x + s * (h!.w + 2 * h!.mx) >= w.w && y + s * (h!.h + 2 * h!.my) >= w.h
    // at scale 1 (a pan) lay it on whole pixels: a fraction would blur the whole layer, and it is off by under half a pixel only while moving
    if (s > 0 && s <= MAX_GROW && Math.abs(w.xf[1] / h!.xf[1] - s) < 1e-9 * s && covers) return s === 1 ? { do: 'blit', s, x: Math.round(x), y: Math.round(y) } : { do: 'blit', s, x, y }
  }
  return { do: 'draw', mx: Math.ceil(w.w * MARGIN), my: Math.ceil(w.h * MARGIN) }
}

/** Tells whether the view is moving: it changed less than SETTLE ms ago. */
export class Motion {
  private last: Xf | null = null; private at = -Infinity
  update(xf: Xf, now: number) {
    if (this.last && !sameXf(this.last, xf)) this.at = now
    this.last = xf
    return now - this.at < SETTLE
  }
  /** Milliseconds until the view counts as still. */
  wait(now: number) { return Math.max(0, this.at + SETTLE - now) }
}

interface Slot extends Held { c: HTMLCanvasElement }

/** The held layers of one canvas, by name, and the timer that draws them crisply once the view is still. */
export class LayerCache {
  private slots = new Map<string, Slot>()
  private motion = new Motion(); private timer = 0; private moving = false; private now = 0; private xf: Xf = [1, 1, 0, 0]
  /** wake: asks for a redraw (the app's draw()). on: false draws every layer each frame, as before the cache (for tests). */
  constructor(private wake: () => void, public on = true) {}
  /** Called once a frame before the layers, with the board's transform (in doubles: the canvas's own is rounded to float32). */
  begin(xf: Xf, now = performance.now()) { this.now = now; this.xf = xf; this.moving = this.on && this.motion.update(xf, now) }
  /** Lay one layer on cx (whose transform is the board's): draw(x) draws it on x, already cleared and transformed. */
  layer(name: string, cx: CanvasRenderingContext2D, key: readonly unknown[], alpha: number, draw: (x: CanvasRenderingContext2D) => void) {
    const c = cx.canvas as HTMLCanvasElement, t = cx.getTransform(), xf = this.xf
    const old = this.slots.get(name) ?? null
    const p = plan(this.on ? old : null, { key, xf, w: c.width, h: c.height }, this.moving)
    if (p.do === 'none') return
    let s = old
    if (p.do === 'draw') {
      if (!s) { s = { c: document.createElement('canvas'), key, xf, mx: 0, my: 0, w: 0, h: 0 }; this.slots.set(name, s) }
      const W = c.width + 2 * p.mx, H = c.height + 2 * p.my
      if (s.c.width !== W || s.c.height !== H) { s.c.width = W; s.c.height = H }
      const x = s.c.getContext('2d')!
      x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, W, H); x.setTransform(t.a, t.b, t.c, t.d, t.e + p.mx, t.f + p.my)
      draw(x)
      Object.assign(s, { key, xf, mx: p.mx, my: p.my, w: c.width, h: c.height })
    }
    cx.save(); cx.setTransform(1, 0, 0, 1, 0, 0); cx.globalAlpha = alpha
    if (p.do === 'blit') cx.drawImage(s!.c, p.x, p.y, s!.c.width * p.s, s!.c.height * p.s)
    else cx.drawImage(s!.c, -s!.mx, -s!.my)
    cx.restore()
    if (this.moving) this.settle()
  }
  /** Once the view is still, draw again so the moving frames' layers are replaced by crisp ones. */
  private settle() {
    clearTimeout(this.timer)
    this.timer = setTimeout(() => { this.timer = 0; this.wake() }, this.motion.wait(this.now) + 1) as unknown as number
  }
}
