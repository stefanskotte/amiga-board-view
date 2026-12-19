import { refText } from './names'
import { farDash } from './dash'
import { silkRuns } from './silk'
import type { Box, Model, PadM, PartM } from './model'
import { centre, segments, weight, type Star } from './star'
import type { Placed } from './notesui'
import type { Viewport } from './view'
import { DARK, pal } from './theme'
import { drawBuild, type BuildDraw } from './buildview'
import type { LayerCache } from './layercache'
import { GND_COLOUR, NC_COLOUR, pinMarks } from './pinmarks'
import { FULL, type Opacity } from './opacity'

/** Highlight colours, in the order new signals take them (the theme's own; these are the dark theme's). */
export const COLOURS = DARK.sel

export interface Layers { other: boolean; inner: boolean; pour: boolean; silk: boolean; labels: boolean; screen?: boolean; exposed?: boolean; marks?: boolean; op?: Opacity }
export interface Selected { n: number; c: string }
/** The star view of the open part: lines to every part it shares a signal with. hot: the line under the cursor or list row. */
export interface StarDraw { from: PartM; s: Star; hot: PartM | null }
/** Nets reached through series parts from a followed signal, in its colour, drawn dashed and see-through (through.ts);
 *  via: the parts passed through, ringed. */
export interface ThroughDraw { nets: Selected[]; via: { part: PartM; c: string }[] }
export interface DrawState { thru?: ThroughDraw | null; shared?: PartM[] | null; layers: Layers; sel: Selected[]; hover: PadM | null; flash: { q: Box; t: number } | null; star: StarDraw | null; notes: Placed[]; noteHot: string | null; build?: BuildDraw | null }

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
    cx.strokeStyle = hot ? pal.hot : pal.star; cx.globalAlpha = hot ? 1 : 0.55; cx.lineWidth = (d.s.pin ? 2 : weight(t.nets.length)) + (hot ? 1.5 : 0)
    cx.beginPath(); cx.moveTo(ax, ay); cx.lineTo(bx, by); cx.stroke()
    cx.setLineDash([]); cx.globalAlpha = 1; cx.fillStyle = hot ? pal.hot : pal.star
    cx.beginPath(); cx.arc(bx, by, hot ? 5 : 3.5, 0, 7); cx.fill()
  }
  if (d.hot) { const q = screenBox(v, d.hot.bb); cx.strokeStyle = pal.hot; cx.lineWidth = 2; cx.strokeRect(q[0] - 4, q[1] - 4, q[2] - q[0] + 8, q[3] - q[1] + 8) }
  const q = screenBox(v, d.from.bb); cx.setLineDash([]); cx.strokeStyle = pal.hot; cx.lineWidth = 2.5; cx.globalAlpha = 1
  cx.strokeRect(q[0] - 4, q[1] - 4, q[2] - q[0] + 8, q[3] - q[1] + 8)
  const [ax, ay] = d.s.pin ? v.toScreen(d.s.pin.x, d.s.pin.y) : v.toScreen(...centre(d.from))
  cx.fillStyle = pal.hot; cx.beginPath(); cx.arc(ax, ay, 5, 0, 7); cx.fill()
}

type ByWidth = Record<string, Path2D>
interface NetPaths { t: ByWidth[]; poly: [number, Path2D][] }
interface Screen { pol: number; w: number; p: Path2D }
interface Paths { bySize: PartM[]; tracks: ByWidth[]; pour: Path2D[]; via: Path2D; pads: Path2D[]; silk: Path2D[]; screen: Screen[][]; exposed: Screen[][]; edge: Path2D; pad: Map<PadM, Path2D>; net: NetPaths[] }

const cache = new WeakMap<Model, Paths>()

const layer = new WeakMap<object, HTMLCanvasElement>()
/** One side's silkscreen (or exposed metal, in colour c0): ink and knock-outs drawn in order on a layer of their own (a
 *  clear part erases only the silkscreen under it, not the copper), then laid on the board. With a LayerCache (the 2D
 *  view) the layer is kept as a bitmap under the name `slot` and only moved while the board moves (layercache.ts). */
function screen(cx: CanvasRenderingContext2D, runs: Screen[], alpha: number, c0 = pal.silk, lc?: LayerCache, slot = '') {
  const c = cx.canvas as HTMLCanvasElement
  if (!runs.length || !c.width || !c.height) return   // a canvas not laid out yet has nothing to draw on
  const ink = (x: CanvasRenderingContext2D) => {
    x.lineCap = x.lineJoin = 'round'; x.fillStyle = x.strokeStyle = c0
    for (const r of runs) {
      x.globalCompositeOperation = r.pol ? 'source-over' : 'destination-out'
      if (r.w) { x.lineWidth = r.w; x.stroke(r.p) } else x.fill(r.p)
    }
    x.globalCompositeOperation = 'source-over'
  }
  if (lc) return lc.layer(slot, cx, [runs, c0], alpha, ink)
  let o = layer.get(c); if (!o) { o = document.createElement('canvas'); layer.set(c, o) }
  if (o.width !== c.width || o.height !== c.height) { o.width = c.width; o.height = c.height }
  const x = o.getContext('2d')!
  x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, o.width, o.height); x.setTransform(cx.getTransform())
  ink(x)
  cx.save(); cx.setTransform(1, 0, 0, 1, 0, 0); cx.globalAlpha = alpha; cx.drawImage(o, 0, 0); cx.restore()
}

/** Ground pins filled in the ground colour, unconnected pins ringed and crossed, on this side and through-hole. Not dimmed
 *  by chosen signals. A pin too small to see gets a dot or a small cross of a few pixels. */
function drawMarks(cx: CanvasRenderingContext2D, m: Model, P: Paths, side: 0 | 1, k: number) {
  const { gnd, nc } = pinMarks(m), px = 1 / k, on = (d: PadM) => d.L === 2 || d.L === side
  cx.globalAlpha = 1; cx.setLineDash([]); cx.fillStyle = GND_COLOUR
  for (const d of gnd) if (on(d)) { cx.fill(P.pad.get(d)!); if (k * Math.min(d.w, d.h) < 5) { cx.beginPath(); cx.arc(d.x, d.y, 2.5 * px, 0, 7); cx.fill() } }
  cx.strokeStyle = NC_COLOUR; cx.lineWidth = 1.5 * px
  for (const d of nc) if (on(d)) {
    const r = Math.max(Math.min(d.w, d.h) / 2, 4 * px) * 0.8
    cx.stroke(P.pad.get(d)!); cx.beginPath(); cx.moveTo(d.x - r, d.y - r); cx.lineTo(d.x + r, d.y + r); cx.moveTo(d.x + r, d.y - r); cx.lineTo(d.x - r, d.y + r); cx.stroke()
  }
}

function ring(p: Path2D, a: number[]) { p.moveTo(a[0], a[1]); for (let i = 2; i < a.length; i += 2) p.lineTo(a[i], a[i + 1]) }

/** Build the Path2D shapes once per board (the slow part of drawing). */
export function paths(m: Model): Paths {
  const hit = cache.get(m); if (hit) return hit
  const d = m.data
  const area = (o: PartM) => (o.bb[2] - o.bb[0]) * (o.bb[3] - o.bb[1])
  const P: Paths = {
    bySize: [...m.parts].sort((a, b) => area(b) - area(a)),
    tracks: [{}, {}, {}, {}], pour: [0, 1, 2, 3].map(() => new Path2D()), via: new Path2D(),
    pads: [new Path2D(), new Path2D(), new Path2D()], silk: [new Path2D(), new Path2D()], screen: [[], []], exposed: [[], []], edge: new Path2D(),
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
  for (const s of d.silk ?? []) ring(P.silk[s[0] ? 1 : 0], s.slice(1))
  for (const a of d.outline) ring(P.edge, a)
  const runs = (its: number[][]) => silkRuns(its).map(r => { const p = new Path2D(); for (const a of r.items) ring(p, a); if (!r.w) p.closePath(); return { pol: r.pol, w: r.w, p } })
  ;(d.silkscreen ?? []).forEach((its, side) => { P.screen[side] = runs(its) })
  ;(d.exposed ?? []).forEach((its, side) => { P.exposed[side] = runs(its) })
  cache.set(m, P); return P
}

/** Draw the board. A port of the original viewer's paint(), with the same colours and alphas. lc: the 2D view's held
 *  layers (left out for the 3D faces, which draw every layer each time). */
export function paint(cx: CanvasRenderingContext2D, m: Model, v: Viewport, s: DrawState, dpr: number, lc?: LayerCache): boolean {
  const P = paths(m), { W, H, k, side } = v, Ly = s.layers
  cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.fillStyle = pal.bg; cx.fillRect(0, 0, W, H)
  cx.setTransform(dpr * k * v.sx, 0, 0, dpr * k, dpr * v.ox, dpr * v.oy); cx.lineCap = cx.lineJoin = 'round'
  lc?.begin([dpr * k * v.sx, dpr * k, dpr * v.ox, dpr * v.oy])
  const px = 1 / k, near = side, far = 1 - side, dim = s.sel.length ? 0.38 : 1
  const { tracks: oT, parts: oP, pins: oN } = Ly.op ?? FULL   // the Layers sliders; highlights stay as they are
  cx.strokeStyle = pal.edge; cx.lineWidth = 1.5 * px; cx.stroke(P.edge)
  const tr = (o: ByWidth, c: string, al: number, mn = 0) => { cx.strokeStyle = c; cx.globalAlpha = al; for (const w in o) { cx.lineWidth = Math.max(+w, mn * px); cx.stroke(o[w]) } cx.globalAlpha = 1 }
  const pour = (L: number, al: number) => { cx.fillStyle = pal.copper[L]; cx.globalAlpha = al * dim; cx.fill(P.pour[L]); cx.globalAlpha = 1 }
  if (Ly.other) { if (Ly.pour) pour(far, 0.12 * oT); tr(P.tracks[far], pal.copper[far], 0.45 * dim * oT, 0.5); cx.fillStyle = pal.copper[far]; cx.globalAlpha = 0.5 * dim * oN; cx.fill(P.pads[far]); cx.globalAlpha = 1 }
  if (Ly.inner) { tr(P.tracks[2], pal.copper[2], 0.7 * dim * oT, 0.5); tr(P.tracks[3], pal.copper[3], 0.7 * dim * oT, 0.5) }
  if (Ly.pour) pour(near, 0.25 * oT)
  tr(P.tracks[near], pal.copper[near], 0.95 * dim * oT, 0.5)
  if (Ly.exposed !== false) screen(cx, P.exposed[near], dim, pal.tin, lc, 'exposed')   // bare metal where the solder mask is open: over the copper, under the pads
  cx.globalAlpha = dim * oT; cx.fillStyle = pal.via; cx.fill(P.via); cx.globalAlpha = dim * oN; cx.fillStyle = pal.padTh; cx.fill(P.pads[2]); cx.fillStyle = side ? pal.padBot : pal.padTop; cx.fill(P.pads[near]); cx.globalAlpha = 1
  if (Ly.marks) drawMarks(cx, m, P, side, k)
  if (Ly.screen !== false && P.screen[0].length + P.screen[1].length) {   // the printed silkscreen, the far side faint
    if (Ly.other) screen(cx, P.screen[far], 0.22 * oP, pal.silk, lc, 'far')   // the held bitmap is laid down at this alpha: a slider needs no redraw of it
    screen(cx, P.screen[near], 0.9 * oP, pal.silk, lc, 'near')
  }
  if (Ly.silk) { cx.strokeStyle = pal.silk; cx.lineWidth = px; if (Ly.other) { cx.globalAlpha = 0.15 * oP; cx.stroke(P.silk[far]) } cx.globalAlpha = 0.6 * oP; cx.stroke(P.silk[near]); cx.globalAlpha = 1 }
  for (const sel of s.sel) {
    const np = P.net[sel.n], n = m.nets[sel.n]
    for (const L of [far, 2, 3, near]) {
      for (const [l, p] of np.poly) if (l === L) { cx.fillStyle = sel.c; cx.globalAlpha = 0.22; cx.fill(p); cx.globalAlpha = 1 }
      if (L === near) { cx.setLineDash([]); tr(np.t[L], sel.c, 1, 2); continue }
      cx.strokeStyle = sel.c; cx.globalAlpha = 0.75   // dashed: a dash pattern for each width, so wide tracks keep their gaps
      for (const w in np.t[L]) { const lw = Math.max(+w, 2 * px); cx.lineWidth = lw; cx.setLineDash(farDash(lw, px)); cx.stroke(np.t[L][w]) }
      cx.globalAlpha = 1
    }
    cx.setLineDash([]); cx.fillStyle = sel.c
    for (const q of n.vias) { cx.beginPath(); cx.arc(q[0], q[1], Math.max(q[2] / 2, 2 * px), 0, 7); cx.fill() }
    for (const d of n.pins) { cx.fill(P.pad.get(d)!); if (k * Math.min(d.w, d.h) < 5) { cx.beginPath(); cx.arc(d.x, d.y, 3 * px, 0, 7); cx.fill() } }
  }
  if (s.thru) drawThrough(cx, m, P, s.thru, k, side)
  if (s.shared?.length) drawShared(cx, s.shared, v, dpr)
  if (s.hover) { cx.strokeStyle = pal.text; cx.lineWidth = 2 * px; cx.stroke(P.pad.get(s.hover)!) }
  let again = false
  if (s.flash) {
    const q = s.flash.q, e = 6 * px, age = performance.now() - s.flash.t
    cx.strokeStyle = pal.text; cx.lineWidth = 3 * px; cx.globalAlpha = 0.35 + 0.65 * Math.abs(Math.cos(age / 220))
    cx.strokeRect(q[0] - e, q[1] - e, q[2] - q[0] + 2 * e, q[3] - q[1] + 2 * e); cx.globalAlpha = 1
    if (age < 3500) again = true; else s.flash = null
  }
  if (s.star) drawStar(cx, s.star, v, dpr)
  if (Ly.labels) {
    cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.textAlign = 'center'; cx.textBaseline = 'middle'; cx.lineWidth = 3; cx.strokeStyle = pal.halo
    const taken: Box[] = []   // label boxes already drawn, in screen pixels: a label that would overlap one is skipped
    for (const o of P.bySize) {
      const q = o.bb, w = (q[2] - q[0]) * k, h = (q[3] - q[1]) * k
      if (Math.max(w, h) < 26) continue
      const [x, y] = v.toScreen((q[0] + q[2]) / 2, (q[1] + q[3]) / 2)
      if (x < -40 || y < -40 || x > W + 40 || y > H + 40) continue
      if (o.side === side || o.th) {
        const fs = Math.max(10, Math.min(15, Math.max(w, h) / 5)); cx.font = '600 ' + fs + 'px system-ui'
        const lb = refText(m.data, o.ref), hw = cx.measureText(lb).width / 2 + 2, hh = fs / 2 + 1, r: Box = [x - hw, y - hh, x + hw, y + hh]
        if (!taken.some(t => t[0] < r[2] && r[0] < t[2] && t[1] < r[3] && r[1] < t[3])) { taken.push(r); cx.fillStyle = pal.text; cx.strokeText(lb, x, y); cx.fillText(lb, x, y) }
      }
      for (const d of o.pads) {
        const z = Math.min(d.w, d.h) * k
        if (z < 13 || !(d.L === 2 || d.L === side)) continue
        const [a, b] = v.toScreen(d.x, d.y)
        if (a < 0 || b < 0 || a > W || b > H) continue
        cx.font = Math.min(12, z * 0.6) + 'px system-ui'; cx.fillStyle = pal.pin; cx.fillText(d.n, a, b)
      }
    }
  }
  if (s.build && drawBuild(cx, m, v, s.build, dpr)) again = true
  drawNotes(cx, s, v, dpr)
  return again
}

/** A net reached through a series part: its tracks in long dashes, its copper areas faint and its pads as rings, in the
 *  followed signal's colour, so it never reads as the signal itself. The parts passed through get a dashed box. */
function drawThrough(cx: CanvasRenderingContext2D, m: Model, P: Paths, t: ThroughDraw, k: number, side: 0 | 1) {
  const px = 1 / k
  for (const sel of t.nets) {
    const np = P.net[sel.n], n = m.nets[sel.n]
    for (const L of [1 - side, 2, 3, side]) {
      for (const [l, p] of np.poly) if (l === L) { cx.fillStyle = sel.c; cx.globalAlpha = 0.1; cx.fill(p) }
      cx.strokeStyle = sel.c; cx.globalAlpha = L === side ? 0.85 : 0.5
      for (const w in np.t[L]) { const lw = Math.max(+w, 1.5 * px); cx.lineWidth = lw; cx.setLineDash([6 * px + 2 * lw, 4 * px + 2 * lw]); cx.stroke(np.t[L][w]) }
    }
    cx.setLineDash([]); cx.globalAlpha = 1; cx.strokeStyle = sel.c; cx.lineWidth = 1.5 * px
    for (const q of n.vias) { cx.beginPath(); cx.arc(q[0], q[1], Math.max(q[2] / 2, 2 * px), 0, 7); cx.stroke() }
    for (const d of n.pins) { cx.stroke(P.pad.get(d)!); if (k * Math.min(d.w, d.h) < 5) { cx.beginPath(); cx.arc(d.x, d.y, 3 * px, 0, 7); cx.stroke() } }
  }
  cx.lineWidth = 1.5 * px
  for (const { part, c } of t.via) {
    const q = part.bb, e = 4 * px
    cx.strokeStyle = c; cx.setLineDash([4 * px, 3 * px]); cx.strokeRect(q[0] - e, q[1] - e, q[2] - q[0] + 2 * e, q[3] - q[1] + 2 * e)
  }
  cx.setLineDash([]); cx.globalAlpha = 1
}
/** The parts every followed signal touches: a box with corner marks, the same size at every zoom. */
function drawShared(cx: CanvasRenderingContext2D, parts: PartM[], v: Viewport, dpr: number) {
  cx.save(); cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.setLineDash([]); cx.globalAlpha = 1; cx.strokeStyle = pal.hot; cx.lineWidth = 2
  for (const o of parts) {
    const q = screenBox(v, o.bb), l = q[0] - 5, t = q[1] - 5, r = q[2] + 5, b = q[3] + 5, c = Math.min(10, (r - l) / 3, (b - t) / 3)
    if (r < 0 || b < 0 || l > v.W || t > v.H) continue
    cx.globalAlpha = 0.45; cx.strokeRect(l, t, r - l, b - t); cx.globalAlpha = 1; cx.lineWidth = 3; cx.beginPath()
    for (const [x, y, dx, dy] of [[l, t, 1, 1], [r, t, -1, 1], [l, b, 1, -1], [r, b, -1, -1]]) { cx.moveTo(x + dx * c, y); cx.lineTo(x, y); cx.lineTo(x, y + dy * c) }
    cx.stroke(); cx.lineWidth = 2
  }
  cx.restore()
}

/** Where each note marker was drawn last, in screen pixels, for clicks: note, left, top, right, bottom. */
export let noteBoxes: [Placed[0], number, number, number, number][] = []
/** The note whose marker is under a screen point, if any. */
export function noteAt(x: number, y: number, tol = 3) {
  for (let i = noteBoxes.length - 1; i >= 0; i--) { const [n, l, t, r, b] = noteBoxes[i]; if (x >= l - tol && x <= r + tol && y >= t - tol && y <= b + tol) return n }
  return null
}
/** Bench notes on top of everything, the same size at every zoom: a tag "✎ U400" at a part's corner, a ring round a pin
 *  with a tag "✎ 12", a square with the first line for a note on the board. The theme's note colour marks the notes
 *  being edited, a grey the other overlays; no signal uses either. Tags that would overlap merge into "+n". */
function drawNotes(cx: CanvasRenderingContext2D, s: DrawState, v: Viewport, dpr: number) {
  noteBoxes = []
  if (!s.notes.length) return
  cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.setLineDash([]); cx.globalAlpha = 1; cx.textAlign = 'left'; cx.textBaseline = 'middle'; cx.font = '600 12px system-ui'
  const drawn: [number, number, number, number, number][] = []   // tag boxes and how many notes each stands for
  const tag = (X: number, Y: number, text: string, bg: string, hot: boolean, n: Placed[0]) => {
    const w = cx.measureText(text).width + 10, h = 18, l = X, t = Y - h
    const over = drawn.find(d => d[0] < l + w && l < d[2] && d[1] < t + h && t < d[3])
    if (over) { over[4]++; noteBoxes.push([n, over[0], over[1], over[2], over[3]]); return }
    drawn.push([l, t, l + w, t + h, 1]); noteBoxes.push([n, l, t, l + w, t + h])
    cx.fillStyle = bg; cx.strokeStyle = hot ? pal.hot : pal.halo; cx.lineWidth = hot ? 2.5 : 1
    cx.beginPath(); cx.roundRect(l, t, w, h, 4); cx.fill(); cx.stroke()
    cx.fillStyle = pal.noteInk; cx.fillText(text, l + 5, t + h / 2 + 0.5)
  }
  for (const [n, x, y, act] of s.notes) {
    const [X, Y] = v.toScreen(x, y)
    if (X < -200 || Y < -40 || X > v.W + 40 || Y > v.H + 40) continue
    const bg = act ? pal.note : pal.noteOther, hot = n.id === s.noteHot
    if (n.at.kind === 'pin') {
      cx.strokeStyle = bg; cx.lineWidth = hot ? 3 : 2; cx.beginPath(); cx.arc(X, Y, 9, 0, 7); cx.stroke()
      tag(X + 7, Y - 7, '✎ ' + n.at.pin, bg, hot, n)
    } else if (n.at.kind === 'part') tag(X + 2, Y - 2, '✎ ' + n.at.part, bg, hot, n)
    else {
      const t0 = n.text.split('\n')[0], l = '✎ ' + (t0.length > 32 ? t0.slice(0, 31) + '…' : t0)
      tag(X - 6, Y + 9, l, bg, hot, n)
    }
  }
  cx.font = '700 11px system-ui'
  for (const [, t, r, , k] of drawn.map(d => [0, d[1], d[2], d[3], d[4]])) if (k > 1) {   // merged: a count badge
    const txt = '+' + (k - 1), w = cx.measureText(txt).width + 8
    cx.fillStyle = pal.hot; cx.beginPath(); cx.roundRect(r - 4, t - 8, w, 15, 7); cx.fill()
    cx.fillStyle = pal.bg; cx.fillText(txt, r, t - 0.5)
  }
}

/** One copper layer on its own, for the 3D stack-up: a see-through sheet with that layer's copper areas, tracks and pads,
 *  the through-hole pads and vias that pass through it, and the chosen signals in their colours. */
export function paintLayer(cx: CanvasRenderingContext2D, m: Model, v: Viewport, L: number, sel: Selected[], label: string, has = true) {
  const P = paths(m), { W, H, k } = v
  cx.setTransform(1, 0, 0, 1, 0, 0); cx.clearRect(0, 0, W, H)
  cx.setTransform(k * v.sx, 0, 0, k, v.ox, v.oy); cx.lineCap = cx.lineJoin = 'round'
  cx.fillStyle = pal.mask; cx.globalAlpha = 0.35; cx.fill(P.edge); cx.globalAlpha = 1; cx.strokeStyle = pal.edge; cx.lineWidth = 2 / k; cx.stroke(P.edge)
  cx.setTransform(1, 0, 0, 1, 0, 0); cx.font = `600 ${Math.round(W / 40)}px system-ui`; cx.textBaseline = 'top'; cx.lineWidth = W / 300; cx.strokeStyle = pal.halo
  cx.fillStyle = has ? pal.text : pal.noteOther; cx.strokeText(label, W / 60, W / 60); cx.fillText(label, W / 60, W / 60)
  if (!has) return   // nothing about this layer is in the data: its outline and its name only
  cx.setTransform(k * v.sx, 0, 0, k, v.ox, v.oy)
  const dim = sel.length ? 0.45 : 1
  cx.fillStyle = pal.copper[L]; cx.globalAlpha = 0.3 * dim; cx.fill(P.pour[L])
  cx.strokeStyle = pal.copper[L]; cx.globalAlpha = 0.95 * dim
  for (const w in P.tracks[L]) { cx.lineWidth = Math.max(+w, 0.6 / k); cx.stroke(P.tracks[L][w]) }
  cx.fillStyle = pal.padTh; cx.fill(P.pads[2]); cx.fill(P.via)
  if (L < 2) { cx.fillStyle = L ? pal.padBot : pal.padTop; cx.fill(P.pads[L]) }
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
