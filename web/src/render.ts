import type { Box, Model, PadM, PartM } from './model'
import { centre, segments, weight, type Star } from './star'
import { markerOffset } from './notes'
import type { Placed } from './notesui'
import type { Viewport } from './view'

/** Highlight colours, in the order new signals take them. */
export const COLOURS = ['#ffe14d', '#4dffb8', '#ff6fcf', '#62d0ff', '#ff9a3d', '#b69cff', '#a8f03c', '#ff6b6b']
const COPPER = ['#b5633f', '#4470b8', '#7d6a3a', '#5d7a4a']

export interface Layers { other: boolean; inner: boolean; pour: boolean; silk: boolean; labels: boolean }
export interface Selected { n: number; c: string }
/** The star view of the open part: lines to every part it shares a signal with. hot: the line under the cursor or list row. */
export interface StarDraw { from: PartM; s: Star; hot: PartM | null }
export interface DrawState { layers: Layers; sel: Selected[]; hover: PadM | null; flash: { q: Box; t: number } | null; star: StarDraw | null; notes: Placed[]; noteHot: string | null }

const STAR = '#ffffff', HOT = '#f0b35a'
function screenBox(v: Viewport, q: Box): Box {
  const a = v.toScreen(q[0], q[1]), b = v.toScreen(q[2], q[3])
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])]
}
/** Drawn in screen pixels, so line weights read the same at every zoom. Dashed: the other part is on the far side. */
function drawStar(cx: CanvasRenderingContext2D, d: StarDraw, v: Viewport, dpr: number) {
  cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.lineCap = 'round'
  const segs = segments(d.s, d.from).sort((a, b) => +(a[4].part === d.hot) - +(b[4].part === d.hot))   // the hot line on top
  for (const [x1, y1, x2, y2, t] of segs) {
    const [ax, ay] = v.toScreen(x1, y1), [bx, by] = v.toScreen(x2, y2), hot = t.part === d.hot
    cx.setLineDash(!t.part.th && t.part.side !== v.side ? [7, 5] : [])
    cx.strokeStyle = hot ? HOT : STAR; cx.globalAlpha = hot ? 1 : 0.55; cx.lineWidth = (d.s.pin ? 2 : weight(t.nets.length)) + (hot ? 1.5 : 0)
    cx.beginPath(); cx.moveTo(ax, ay); cx.lineTo(bx, by); cx.stroke()
    cx.setLineDash([]); cx.globalAlpha = 1; cx.fillStyle = hot ? HOT : STAR
    cx.beginPath(); cx.arc(bx, by, hot ? 5 : 3.5, 0, 7); cx.fill()
  }
  if (d.hot) { const q = screenBox(v, d.hot.bb); cx.strokeStyle = HOT; cx.lineWidth = 2; cx.strokeRect(q[0] - 4, q[1] - 4, q[2] - q[0] + 8, q[3] - q[1] + 8) }
  const q = screenBox(v, d.from.bb); cx.setLineDash([]); cx.strokeStyle = HOT; cx.lineWidth = 2.5; cx.globalAlpha = 1
  cx.strokeRect(q[0] - 4, q[1] - 4, q[2] - q[0] + 8, q[3] - q[1] + 8)
  const [ax, ay] = d.s.pin ? v.toScreen(d.s.pin.x, d.s.pin.y) : v.toScreen(...centre(d.from))
  cx.fillStyle = HOT; cx.beginPath(); cx.arc(ax, ay, 5, 0, 7); cx.fill()
}

type ByWidth = Record<string, Path2D>
interface NetPaths { t: ByWidth[]; poly: [number, Path2D][] }
interface Paths { bySize: PartM[]; tracks: ByWidth[]; pour: Path2D[]; via: Path2D; pads: Path2D[]; silk: Path2D[]; edge: Path2D; pad: Map<PadM, Path2D>; net: NetPaths[] }

const cache = new WeakMap<Model, Paths>()

function ring(p: Path2D, a: number[]) { p.moveTo(a[0], a[1]); for (let i = 2; i < a.length; i += 2) p.lineTo(a[i], a[i + 1]) }

/** Build the Path2D shapes once per board (the slow part of drawing). */
export function paths(m: Model): Paths {
  const hit = cache.get(m); if (hit) return hit
  const d = m.data
  const area = (o: PartM) => (o.bb[2] - o.bb[0]) * (o.bb[3] - o.bb[1])
  const P: Paths = {
    bySize: [...m.parts].sort((a, b) => area(b) - area(a)),
    tracks: [{}, {}, {}, {}], pour: [0, 1, 2, 3].map(() => new Path2D()), via: new Path2D(),
    pads: [new Path2D(), new Path2D(), new Path2D()], silk: [new Path2D(), new Path2D()], edge: new Path2D(),
    pad: new Map(), net: d.nets.map(() => ({ t: [{}, {}, {}, {}], poly: [] })),
  }
  for (const t of d.tracks) for (let L = 0; L < 4; L++) {
    const s = t[1 + L] as number[]
    for (let i = 0; i < s.length; i += 5) for (const o of t[0] < 0 ? [P.tracks[L]] : [P.tracks[L], P.net[t[0]].t[L]]) {
      const p = o[s[i + 4]] ??= new Path2D(); p.moveTo(s[i], s[i + 1]); p.lineTo(s[i + 2], s[i + 3])
    }
  }
  for (const [L, n, a] of d.polys) { const p = new Path2D(); ring(p, a); p.closePath(); P.pour[L].addPath(p); if (n >= 0) P.net[n].poly.push([L, p]) }
  for (const v of d.vias) { P.via.moveTo(v[0] + v[2] / 2, v[1]); P.via.arc(v[0], v[1], v[2] / 2, 0, 7) }
  for (const o of m.parts) {
    for (const q of o.pads) {
      const r = -q.a * Math.PI / 180, C = Math.cos(r), S = Math.sin(r)
      const u = new Path2D(), p = new Path2D()
      if (q.round) u.roundRect(-q.w / 2, -q.h / 2, q.w, q.h, Math.min(q.w, q.h) / 2); else u.rect(-q.w / 2, -q.h / 2, q.w, q.h)
      p.addPath(u, new DOMMatrix([C, S, -S, C, q.x, q.y])); P.pads[q.L].addPath(p); P.pad.set(q, p)
    }
    for (const s of o.outlines) ring(P.silk[o.side], s)
  }
  for (const a of d.outline) ring(P.edge, a)
  cache.set(m, P); return P
}

/** Draw the board. A port of the original viewer's paint(), with the same colours and alphas. */
export function paint(cx: CanvasRenderingContext2D, m: Model, v: Viewport, s: DrawState, dpr: number): boolean {
  const P = paths(m), { W, H, k, side } = v, Ly = s.layers
  cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.fillStyle = '#14171c'; cx.fillRect(0, 0, W, H)
  cx.setTransform(dpr * k * v.sx, 0, 0, dpr * k, dpr * v.ox, dpr * v.oy); cx.lineCap = cx.lineJoin = 'round'
  const px = 1 / k, near = side, far = 1 - side, dim = s.sel.length ? 0.38 : 1
  cx.strokeStyle = '#75829a'; cx.lineWidth = 1.5 * px; cx.stroke(P.edge)
  const tr = (o: ByWidth, c: string, al: number, mn = 0) => { cx.strokeStyle = c; cx.globalAlpha = al; for (const w in o) { cx.lineWidth = Math.max(+w, mn * px); cx.stroke(o[w]) } cx.globalAlpha = 1 }
  const pour = (L: number, al: number) => { cx.fillStyle = COPPER[L]; cx.globalAlpha = al * dim; cx.fill(P.pour[L]); cx.globalAlpha = 1 }
  if (Ly.other) { if (Ly.pour) pour(far, 0.12); tr(P.tracks[far], COPPER[far], 0.45 * dim, 0.5); cx.fillStyle = COPPER[far]; cx.globalAlpha = 0.5 * dim; cx.fill(P.pads[far]); cx.globalAlpha = 1 }
  if (Ly.inner) { tr(P.tracks[2], COPPER[2], 0.7 * dim, 0.5); tr(P.tracks[3], COPPER[3], 0.7 * dim, 0.5) }
  if (Ly.pour) pour(near, 0.25)
  tr(P.tracks[near], COPPER[near], 0.95 * dim, 0.5)
  cx.globalAlpha = dim; cx.fillStyle = '#8b93a1'; cx.fill(P.via); cx.fillStyle = '#c9ced6'; cx.fill(P.pads[2]); cx.fillStyle = side ? '#9dbbec' : '#e6b08f'; cx.fill(P.pads[near]); cx.globalAlpha = 1
  if (Ly.silk) { cx.strokeStyle = '#e9ecf1'; cx.lineWidth = px; if (Ly.other) { cx.globalAlpha = 0.15; cx.stroke(P.silk[far]) } cx.globalAlpha = 0.6; cx.stroke(P.silk[near]); cx.globalAlpha = 1 }
  for (const sel of s.sel) {
    const np = P.net[sel.n], n = m.nets[sel.n]
    for (const L of [far, 2, 3, near]) {
      for (const [l, p] of np.poly) if (l === L) { cx.fillStyle = sel.c; cx.globalAlpha = 0.22; cx.fill(p); cx.globalAlpha = 1 }
      cx.setLineDash(L === near ? [] : [6 * px, 5 * px]); tr(np.t[L], sel.c, L === near ? 1 : 0.75, 2)
    }
    cx.setLineDash([]); cx.fillStyle = sel.c
    for (const q of n.vias) { cx.beginPath(); cx.arc(q[0], q[1], Math.max(q[2] / 2, 2 * px), 0, 7); cx.fill() }
    for (const d of n.pins) { cx.fill(P.pad.get(d)!); if (k * Math.min(d.w, d.h) < 5) { cx.beginPath(); cx.arc(d.x, d.y, 3 * px, 0, 7); cx.fill() } }
  }
  if (s.hover) { cx.strokeStyle = '#fff'; cx.lineWidth = 2 * px; cx.stroke(P.pad.get(s.hover)!) }
  let again = false
  if (s.flash) {
    const q = s.flash.q, e = 6 * px, age = performance.now() - s.flash.t
    cx.strokeStyle = '#fff'; cx.lineWidth = 3 * px; cx.globalAlpha = 0.35 + 0.65 * Math.abs(Math.cos(age / 220))
    cx.strokeRect(q[0] - e, q[1] - e, q[2] - q[0] + 2 * e, q[3] - q[1] + 2 * e); cx.globalAlpha = 1
    if (age < 3500) again = true; else s.flash = null
  }
  if (s.star) drawStar(cx, s.star, v, dpr)
  if (Ly.labels) {
    cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.textAlign = 'center'; cx.textBaseline = 'middle'; cx.lineWidth = 3; cx.strokeStyle = '#0b0d10'
    const taken: Box[] = []   // label boxes already drawn, in screen pixels: a label that would overlap one is skipped
    for (const o of P.bySize) {
      const q = o.bb, w = (q[2] - q[0]) * k, h = (q[3] - q[1]) * k
      if (Math.max(w, h) < 26) continue
      const [x, y] = v.toScreen((q[0] + q[2]) / 2, (q[1] + q[3]) / 2)
      if (x < -40 || y < -40 || x > W + 40 || y > H + 40) continue
      if (o.side === side || o.th) {
        const fs = Math.max(10, Math.min(15, Math.max(w, h) / 5)); cx.font = '600 ' + fs + 'px system-ui'
        const hw = cx.measureText(o.ref).width / 2 + 2, hh = fs / 2 + 1, r: Box = [x - hw, y - hh, x + hw, y + hh]
        if (!taken.some(t => t[0] < r[2] && r[0] < t[2] && t[1] < r[3] && r[1] < t[3])) { taken.push(r); cx.fillStyle = '#fff'; cx.strokeText(o.ref, x, y); cx.fillText(o.ref, x, y) }
      }
      for (const d of o.pads) {
        const z = Math.min(d.w, d.h) * k
        if (z < 13 || !(d.L === 2 || d.L === side)) continue
        const [a, b] = v.toScreen(d.x, d.y)
        if (a < 0 || b < 0 || a > W || b > H) continue
        cx.font = Math.min(12, z * 0.6) + 'px system-ui'; cx.fillStyle = '#14171c'; cx.fillText(d.n, a, b)
      }
    }
  }
  drawNotes(cx, s, v, dpr)
  return again
}

/** Bench notes on top of everything: a square for a note on the board, a dot for a pin or part note. Yellow: the overlay
 *  being edited; blue: other overlays. A note on the board shows its first line. */
function drawNotes(cx: CanvasRenderingContext2D, s: DrawState, v: Viewport, dpr: number) {
  if (!s.notes.length) return
  cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.setLineDash([]); cx.globalAlpha = 1; cx.textAlign = 'left'; cx.textBaseline = 'middle'; cx.font = '600 12px system-ui'
  for (const [n, x, y, act] of s.notes) {
    const [X0, Y0] = v.toScreen(x, y), [ox, oy] = markerOffset(n), X = X0 + ox, Y = Y0 + oy
    if (X < -200 || Y < -20 || X > v.W + 20 || Y > v.H + 20) continue
    const c = act ? '#ffd84d' : '#7fb2ff', hot = n.id === s.noteHot
    cx.fillStyle = c; cx.strokeStyle = hot ? '#fff' : '#0b0d10'; cx.lineWidth = hot ? 2.5 : 1.5
    cx.beginPath()
    if (n.at.kind === 'board') cx.roundRect(X - 8, Y - 8, 16, 16, 3); else cx.arc(X, Y, 6, 0, 7)
    cx.fill(); cx.stroke()
    if (n.at.kind === 'board') {
      cx.strokeStyle = '#0b0d10'; cx.lineWidth = 1.2; cx.beginPath(); for (const d of [-3, 0, 3]) { cx.moveTo(X - 4, Y + d); cx.lineTo(X + 4, Y + d) } cx.stroke()
      const t = n.text.split('\n')[0], l = t.length > 32 ? t.slice(0, 31) + '…' : t
      cx.lineWidth = 3; cx.strokeStyle = '#0b0d10'; cx.strokeText(l, X + 12, Y); cx.fillStyle = c; cx.fillText(l, X + 12, Y)
    }
  }
}

/** One copper layer on its own, for the 3D stack-up: a see-through sheet with that layer's copper areas, tracks and pads,
 *  the through-hole pads and vias that pass through it, and the chosen signals in their colours. */
export function paintLayer(cx: CanvasRenderingContext2D, m: Model, v: Viewport, L: number, sel: Selected[], label: string, has = true) {
  const P = paths(m), { W, H, k } = v
  cx.setTransform(1, 0, 0, 1, 0, 0); cx.clearRect(0, 0, W, H)
  cx.setTransform(k * v.sx, 0, 0, k, v.ox, v.oy); cx.lineCap = cx.lineJoin = 'round'
  cx.fillStyle = 'rgba(40,52,40,0.35)'; cx.fill(P.edge); cx.strokeStyle = '#75829a'; cx.lineWidth = 2 / k; cx.stroke(P.edge)
  cx.setTransform(1, 0, 0, 1, 0, 0); cx.font = `600 ${Math.round(W / 40)}px system-ui`; cx.textBaseline = 'top'; cx.lineWidth = W / 300; cx.strokeStyle = '#0b0d10'
  cx.fillStyle = has ? '#e9ecf1' : '#f0b35a'; cx.strokeText(label, W / 60, W / 60); cx.fillText(label, W / 60, W / 60)
  if (!has) return   // nothing about this layer is in the data: its outline and its name only
  cx.setTransform(k * v.sx, 0, 0, k, v.ox, v.oy)
  const dim = sel.length ? 0.45 : 1
  cx.fillStyle = COPPER[L]; cx.globalAlpha = 0.3 * dim; cx.fill(P.pour[L])
  cx.strokeStyle = COPPER[L]; cx.globalAlpha = 0.95 * dim
  for (const w in P.tracks[L]) { cx.lineWidth = Math.max(+w, 0.6 / k); cx.stroke(P.tracks[L][w]) }
  cx.fillStyle = '#c9ced6'; cx.fill(P.pads[2]); cx.fill(P.via)
  if (L < 2) { cx.fillStyle = L ? '#9dbbec' : '#e6b08f'; cx.fill(P.pads[L]) }
  cx.globalAlpha = 1
  for (const s of sel) {
    const np = P.net[s.n]
    for (const [l, p] of np.poly) if (l === L) { cx.fillStyle = s.c; cx.globalAlpha = 0.3; cx.fill(p); cx.globalAlpha = 1 }
    cx.strokeStyle = s.c; for (const w in np.t[L]) { cx.lineWidth = Math.max(+w, 2 / k); cx.stroke(np.t[L][w]) }
    cx.fillStyle = s.c
    for (const d of m.nets[s.n].pins) if (d.L === 2 || d.L === L) cx.fill(P.pad.get(d)!)
    for (const q of m.nets[s.n].vias) { cx.beginPath(); cx.arc(q[0], q[1], Math.max(q[2] / 2, 2 / k), 0, 7); cx.fill() }
  }
}
