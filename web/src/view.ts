import type { Box } from './model'

/** Closest zoom: 1.5 px per 0.01 mm, so a 0.5 mm pin pitch is 75 px. Further in shows only blank copper. */
export const MAX_ZOOM = 1.5

/** Screen <-> board transform. The bottom side is drawn mirrored, as if the board were turned over. */
export class Viewport {
  k = 1; ox = 0; oy = 0; side: 0 | 1 = 0; W = 0; H = 0
  get sx() { return this.side ? -1 : 1 }
  toScreen(x: number, y: number): [number, number] { return [x * this.k * this.sx + this.ox, y * this.k + this.oy] }
  toBoard(X: number, Y: number): [number, number] { return [(X - this.ox) / this.k * this.sx, (Y - this.oy) / this.k] }
  /** inset: screen pixels covered on the right and at the bottom (the open panel), which the box keeps clear of. */
  fit(q: Box, margin = 0.94, maxK = 1e9, inset: [number, number] = [0, 0]) {
    const w = q[2] - q[0] || 1, h = q[3] - q[1] || 1, W = Math.max(this.W - inset[0], this.W * 0.3), H = Math.max(this.H - inset[1], this.H * 0.3)
    this.k = Math.min(W / w, H / h, maxK) * margin
    this.ox = W / 2 - (q[0] + q[2]) / 2 * this.k * this.sx
    this.oy = H / 2 - (q[1] + q[3]) / 2 * this.k
  }
  zoomAt(X: number, Y: number, f: number) {
    const n = Math.max(0.005, Math.min(MAX_ZOOM, this.k * f)); f = n / this.k
    this.ox = X - (X - this.ox) * f; this.oy = Y - (Y - this.oy) * f; this.k = n
  }
  setSide(s: 0 | 1) {
    if (s === this.side) return
    const [x] = this.toBoard(this.W / 2, 0)
    this.side = s
    this.ox = this.W / 2 - x * this.k * this.sx
  }
}

/** Turns wheel events into zoom. A mouse notch is eased over a few frames so it doesn't jump;
 *  trackpad scrolling and pinch (many small events, or ctrl) are already smooth and pass straight through. */
export class WheelZoom {
  private q = 0; private x = 0; private y = 0
  /** Returns a factor to apply now, or null when the step was queued for step(). */
  add(x: number, y: number, dy: number, mode: number, ctrl: boolean, H: number): number | null {
    const px = dy * (mode === 1 ? 33 : mode === 2 ? H : 1)   // Firefox: 3 lines a notch, about 100 px as in Chrome
    if (mode === 0 && Math.abs(dy) < 40) return Math.exp(-px * (ctrl ? 0.01 : 0.0016))   // trackpad scroll or pinch (ctrl)
    this.q += -px * 0.0016; this.x = x; this.y = y
    return null
  }
  /** Drop what is queued: the view was moved some other way, or the zoom hit its limit. */
  clear() { this.q = 0 }
  /** The part of the queued zoom due after dt ms, as [x, y, factor]; null when there is none left. */
  step(dt: number): [number, number, number] | null {
    if (!this.q) return null
    let a = this.q * (1 - Math.exp(-dt / 40))
    if (Math.abs(this.q - a) < 1e-3) a = this.q
    this.q -= a
    return [this.x, this.y, Math.exp(a)]
  }
}

/** What a wheel event does, in 2D and 3D alike, the way a Mac trackpad is used: a two-finger swipe moves the board (pixels, as the
 *  browser scrolls), a pinch (Ctrl wheel) zooms, and a mouse wheel notch zooms. zoom is the factor for the distance to the
 *  board: below 1 is closer (in 2D the scale grows by 1/zoom). pad says whether the gesture is a trackpad's; WheelSort decides it
 *  once per gesture. Left out, one event is judged on its own: a sideways part or a step under 8 px is a trackpad. */
export function wheelGesture(dx: number, dy: number, mode: number, ctrl: boolean, H: number, pad?: boolean): { pan: [number, number] } | { zoom: number } {
  const k = mode === 1 ? 33 : mode === 2 ? H : 1, px = dx * k, py = dy * k
  if (ctrl) return { zoom: Math.exp(py * 0.01) }
  if (mode === 0 && (pad ?? startsLikePad(dx, dy))) return { pan: [px, py] }
  return { zoom: Math.exp(py * 0.0016) }
}

/** The first event of a gesture: a trackpad swipe starts at 1-10 px and often sideways; a Mac mouse notch is 12-13 px, straight down. */
function startsLikePad(dx: number, dy: number) { return dx !== 0 || Math.abs(dy) < 8 }

/** Tells a trackpad from a mouse once per gesture, not per event: a mouse turned slowly sends lone 12-13 px notches, which a
 *  per-event size test took for a swipe, and a swipe's momentum sends steps of 100 px and more, which it took for a notch.
 *  Events less than 50 ms apart belong to the gesture before them (a swipe comes every 8 ms, a fast mouse every 38-59). */
export class WheelSort {
  private last = -1e9; private pad = false
  gesture(dx: number, dy: number, mode: number, ctrl: boolean, H: number, t: number) {
    if (t - this.last >= 50) this.pad = mode === 0 && !ctrl && startsLikePad(dx, dy)
    this.last = t
    return wheelGesture(dx, dy, mode, ctrl, H, this.pad)
  }
}

/** The 3D pivot (the point the view turns about) after a zoom from distance d0 to d1, home being the distance that shows
 * the whole board. Zooming in leaves it where it is; zooming out moves it toward the board's middle (0, 0, 0) in step,
 * so it is back there once the whole board is in view. Without this a pan to the board's edge left the board turning
 * about that edge after zooming out (reported 21 December 2026). */
export function homeward(t: [number, number, number], d0: number, d1: number, home: number): [number, number, number] {
  if (d1 <= d0) return t
  const k = d1 >= home || d0 >= home ? 0 : (home - d1) / (home - d0)
  return k === 0 ? [0, 0, 0] : [t[0] * k, t[1] * k, t[2] * k]
}
