import type { Box } from './model'

/** Closest zoom: 1.5 px per 0.01 mm, so a 0.5 mm pin pitch is 75 px. Further in shows only blank copper. */
export const MAX_ZOOM = 1.5

/** Screen <-> board transform. The bottom side is drawn mirrored, as if the board were turned over. */
export class Viewport {
  k = 1; ox = 0; oy = 0; side: 0 | 1 = 0; W = 0; H = 0
  get sx() { return this.side ? -1 : 1 }
  toScreen(x: number, y: number): [number, number] { return [x * this.k * this.sx + this.ox, y * this.k + this.oy] }
  toBoard(X: number, Y: number): [number, number] { return [(X - this.ox) / this.k * this.sx, (Y - this.oy) / this.k] }
  fit(q: Box, margin = 0.94, maxK = 1e9) {
    const w = q[2] - q[0] || 1, h = q[3] - q[1] || 1
    this.k = Math.min(this.W / w, this.H / h, maxK) * margin
    this.ox = this.W / 2 - (q[0] + q[2]) / 2 * this.k * this.sx
    this.oy = this.H / 2 - (q[1] + q[3]) / 2 * this.k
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
