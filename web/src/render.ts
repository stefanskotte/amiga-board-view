import { refText } from './names'
import { farDash } from './dash'
import { silkRuns } from './silk'
import type { Box, Model, PadM, PartM } from './model'
import { centre, segments, weight, type Star } from './star'
import type { Viewport } from './view'
import { DARK, pal } from './theme'
import { drawBuild, type BuildDraw } from './buildview'
import type { LayerCache } from './layercache'
import { GND_COLOUR, NC_COLOUR, pinMarks } from './pinmarks'
import { FULL, type Opacity } from './opacity'
import { boardRings } from './board3d'
import { onSheet, SHEET } from './pcb'
import { layerOn, padOn, throughOn, type Copper } from './copper'

/** Highlight colours, in the order new signals take them (the theme's own; these are the dark theme's). */
export const COLOURS = DARK.sel

export interface Layers { other: boolean; inner: boolean; pour: boolean; silk: boolean; labels: boolean; screen?: boolean; exposed?: boolean; marks?: boolean; op?: Opacity
  /** The copper layers shown, by layer number (copper.ts); left out, all are. Chosen signals keep to them too. */
  copper?: Copper }
export interface Selected { n: number; c: string }
/** The star view of the open part: lines to every part it shares a signal with. hot: the line under the cursor or list row. */
export interface StarDraw { from: PartM; s: Star; hot: PartM | null }
/** Nets reached through series parts from a followed signal, in its colour, drawn dashed and see-through (through.ts);
 *  via: the parts passed through, ringed. */
export interface ThroughDraw { nets: Selected[]; via: { part: PartM; c: string }[] }
/** Two parts paired (setMate): the signals they share, each in a colour of its own (star.ts pairNets), drawn like followed
 *  signals so the traces between the two stand out; fainter while a signal is followed, so that one stands out in turn.
 *  view: 0 the whole board; 1 the other parts hidden (their outlines, labels and the printed silkscreen), the copper kept;
 *  2 only the two parts and the copper of the signals between them (and of any followed signal). */
export interface PairDraw { nets: Selected[]; parts: PartM[]; view?: PairView
  /** A common job's area round its parts (jobs.ts: the battery's surroundings), drawn dashed. */
  area?: Box; round?: number }
export type PairView = 0 | 1 | 2
export interface DrawState { pair?: PairDraw | null; thru?: ThroughDraw | null; shared?: PartM[] | null; layers: Layers; sel: Selected[]; hover: PadM | null; flash: { q: Box; t: number } | null; star: StarDraw | null; build?: BuildDraw | null
  /** The note flags, drawn last in screen pixels (notesui.ts). */
  flags?: ((cx: CanvasRenderingContext2D) => void) | null }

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
interface Paths { bySize: PartM[]; tracks: ByWidth[]; pour: Path2D[]; via: Path2D; pads: Path2D[]; silk: Path2D[]; screen: Screen[][]; exposed: Screen[][]; edge: Path2D; face: Path2D; pad: Map<PadM, Path2D>; net: NetPaths[] }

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
function drawMarks(cx: CanvasRenderingContext2D, m: Model, P: Paths, side: 0 | 1, k: number, cu: Copper) {
  const { gnd, nc } = pinMarks(m), px = 1 / k, on = (d: PadM) => (d.L === 2 || d.L === side) && padOn(cu, d.L)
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
    pads: [new Path2D(), new Path2D(), new Path2D()], silk: [new Path2D(), new Path2D()], screen: [[], []], exposed: [[], []], edge: new Path2D(), face: new Path2D(),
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
  for (const a of boardRings(d.outline, m.box)) { ring(P.face, a); P.face.closePath() }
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
  const px = 1 / k, near = side, far = 1 - side
  const hl = s.pair ? s.pair.nets.filter(x => !s.sel.some(y => y.n === x.n)) : [], dim = s.sel.length || hl.length ? 0.38 : 1   // the pair's signals not followed
  const { tracks: oT, parts: oP, pins: oN } = Ly.op ?? FULL   // the Layers sliders; highlights stay as they are
  const cu = Ly.copper, on = (L: number) => layerOn(cu, L), thru = throughOn(cu)   // the copper layer switches; all on draws as before
  const pv = s.pair?.view ?? 0, keep = pv ? new Set(s.pair!.parts) : null, copper = pv !== 2   // a pair's view: the other parts, and in view 2 all other copper, left out
  if (pal.board) { cx.fillStyle = pal.board; cx.fill(P.face, 'evenodd') }
  cx.strokeStyle = pal.edge; cx.lineWidth = 1.5 * px; cx.stroke(P.edge)
  const tr = (o: ByWidth, c: string, al: number, mn = 0) => { cx.strokeStyle = c; cx.globalAlpha = al; for (const w in o) { cx.lineWidth = Math.max(+w, mn * px); cx.stroke(o[w]) } cx.globalAlpha = 1 }
  const pour = (L: number, al: number) => { cx.fillStyle = pal.copper[L]; cx.globalAlpha = al * dim; cx.fill(P.pour[L]); cx.globalAlpha = 1 }
  if (copper) {
  if (Ly.other && on(far)) { if (Ly.pour) pour(far, 0.12 * oT); tr(P.tracks[far], pal.copper[far], 0.45 * dim * oT, 0.5); cx.fillStyle = pal.copper[far]; cx.globalAlpha = 0.5 * dim * oN; cx.fill(P.pads[far]); cx.globalAlpha = 1 }
  if (Ly.inner) { if (on(2)) tr(P.tracks[2], pal.copper[2], 0.7 * dim * oT, 0.5); if (on(3)) tr(P.tracks[3], pal.copper[3], 0.7 * dim * oT, 0.5) }
  if (Ly.pour && on(near)) pour(near, 0.25 * oT)
  if (on(near)) tr(P.tracks[near], pal.copper[near], 0.95 * dim * oT, 0.5)
  if (Ly.exposed !== false) screen(cx, P.exposed[near], dim, pal.tin, lc, 'exposed')   // bare metal where the solder mask is open: over the copper, under the pads
  cx.globalAlpha = dim * oT; cx.fillStyle = pal.via; if (thru) cx.fill(P.via); cx.globalAlpha = dim * oN; cx.fillStyle = pal.padTh; if (thru) cx.fill(P.pads[2]); cx.fillStyle = side ? pal.padBot : pal.padTop; if (on(near)) cx.fill(P.pads[near]); cx.globalAlpha = 1
  if (Ly.marks) drawMarks(cx, m, P, side, k, cu)
  } else for (const o of keep!) for (const d of o.pads) {   // only the two parts' own pads
    if (!(d.L === 2 || d.L === near || Ly.other && d.L === far) || !padOn(cu, d.L)) continue
    cx.globalAlpha = (d.L === far ? 0.5 : 1) * dim * oN; cx.fillStyle = d.L === 2 ? pal.padTh : d.L ? pal.padBot : pal.padTop; cx.fill(P.pad.get(d)!); cx.globalAlpha = 1
  }
  if (keep) {   // the two parts' own outlines, no printed silkscreen (it is one picture of every part)
    if (Ly.silk) { cx.strokeStyle = pal.silk; cx.lineWidth = px; for (const o of keep) { if (!o.th && o.side !== near && !Ly.other) continue; const p = new Path2D(); for (const a of o.outlines) ring(p, a); cx.globalAlpha = (o.th || o.side === near ? 0.6 : 0.15) * oP; cx.stroke(p) } cx.globalAlpha = 1 }
  } else if (Ly.screen !== false && P.screen[0].length + P.screen[1].length) {   // the printed silkscreen, the far side faint
    if (Ly.other) screen(cx, P.screen[far], 0.22 * oP, pal.silk, lc, 'far')   // the held bitmap is laid down at this alpha: a slider needs no redraw of it
    screen(cx, P.screen[near], 0.9 * oP, pal.silk, lc, 'near')
  }
  if (Ly.silk && !keep) { cx.strokeStyle = pal.silk; cx.lineWidth = px; if (Ly.other) { cx.globalAlpha = 0.15 * oP; cx.stroke(P.silk[far]) } cx.globalAlpha = 0.6 * oP; cx.stroke(P.silk[near]); cx.globalAlpha = 1 }
  const signal = (sel: Selected, al: number) => {   // a followed signal (al 1) or a pair's (fainter while one is followed)
    const np = P.net[sel.n], n = m.nets[sel.n]
    for (const L of [far, 2, 3, near]) {
      if (!on(L)) continue   // a layer switched off hides the signal's copper there too, as its sheet does in 3D
      for (const [l, p] of np.poly) if (l === L) { cx.fillStyle = sel.c; cx.globalAlpha = 0.22 * al; cx.fill(p); cx.globalAlpha = 1 }
      if (L === near) { cx.setLineDash([]); tr(np.t[L], sel.c, al, 2); continue }
      cx.strokeStyle = sel.c; cx.globalAlpha = 0.75 * al   // dashed: a dash pattern for each width, so wide tracks keep their gaps
      for (const w in np.t[L]) { const lw = Math.max(+w, 2 * px); cx.lineWidth = lw; cx.setLineDash(farDash(lw, px)); cx.stroke(np.t[L][w]) }
      cx.globalAlpha = 1
    }
    cx.setLineDash([]); cx.fillStyle = sel.c; cx.globalAlpha = al
    if (thru) for (const q of n.vias) { cx.beginPath(); cx.arc(q[0], q[1], Math.max(q[2] / 2, 2 * px), 0, 7); cx.fill() }
    for (const d of n.pins) { if (!padOn(cu, d.L)) continue; cx.fill(P.pad.get(d)!); if (k * Math.min(d.w, d.h) < 5) { cx.beginPath(); cx.arc(d.x, d.y, 3 * px, 0, 7); cx.fill() } }
    cx.globalAlpha = 1
  }
  for (const x of hl) signal(x, s.sel.length ? 0.3 : 1)
  for (const x of s.sel) signal(x, 1)
  if (s.thru) drawThrough(cx, m, P, s.thru, k, side, cu)
  if (s.pair?.area) { const q = s.pair.area; cx.setLineDash([8 * px, 6 * px]); cx.strokeStyle = pal.hot; cx.lineWidth = 2 * px; cx.globalAlpha = 0.8; cx.beginPath(); cx.roundRect(q[0], q[1], q[2] - q[0], q[3] - q[1], s.pair.round ?? 0); cx.stroke(); cx.setLineDash([]); cx.globalAlpha = 1 }
  if (s.shared?.length) drawShared(cx, s.shared, v, dpr)
  if (s.hover) { cx.strokeStyle = pal.mark; cx.lineWidth = 2 * px; cx.stroke(P.pad.get(s.hover)!) }
  let again = false
  if (s.flash) {
    const q = s.flash.q, e = 6 * px, age = performance.now() - s.flash.t
    cx.strokeStyle = pal.mark; cx.lineWidth = 3 * px; cx.globalAlpha = 0.35 + 0.65 * Math.abs(Math.cos(age / 220))
    cx.strokeRect(q[0] - e, q[1] - e, q[2] - q[0] + 2 * e, q[3] - q[1] + 2 * e); cx.globalAlpha = 1
    if (age < 3500) again = true; else s.flash = null
  }
  if (s.star) drawStar(cx, s.star, v, dpr)
  if (Ly.labels) {
    cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.textAlign = 'center'; cx.textBaseline = 'middle'; cx.lineWidth = 3; cx.strokeStyle = pal.halo
    const taken: Box[] = []   // label boxes already drawn, in screen pixels: a label that would overlap one is skipped
    for (const o of P.bySize) {
      if (keep && !keep.has(o)) continue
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
        if (z < 13 || !(d.L === 2 || d.L === side) || !padOn(cu, d.L)) continue
        const [a, b] = v.toScreen(d.x, d.y)
        if (a < 0 || b < 0 || a > W || b > H) continue
        cx.font = Math.min(12, z * 0.6) + 'px system-ui'; cx.fillStyle = pal.pin; cx.fillText(d.n, a, b)
      }
    }
  }
  if (s.build && drawBuild(cx, m, v, s.build, dpr)) again = true
  if (s.flags) { cx.setTransform(dpr, 0, 0, dpr, 0, 0); s.flags(cx) }
  return again
}

/** A net reached through a series part: its tracks in long dashes, its copper areas faint and its pads as rings, in the
 *  followed signal's colour, so it never reads as the signal itself. The parts passed through get a dashed box. */
function drawThrough(cx: CanvasRenderingContext2D, m: Model, P: Paths, t: ThroughDraw, k: number, side: 0 | 1, cu: Copper) {
  const px = 1 / k
  for (const sel of t.nets) {
    const np = P.net[sel.n], n = m.nets[sel.n]
    for (const L of [1 - side, 2, 3, side]) {
      if (!layerOn(cu, L)) continue
      for (const [l, p] of np.poly) if (l === L) { cx.fillStyle = sel.c; cx.globalAlpha = 0.1; cx.fill(p) }
      cx.strokeStyle = sel.c; cx.globalAlpha = L === side ? 0.85 : 0.5
      for (const w in np.t[L]) { const lw = Math.max(+w, 1.5 * px); cx.lineWidth = lw; cx.setLineDash([6 * px + 2 * lw, 4 * px + 2 * lw]); cx.stroke(np.t[L][w]) }
    }
    cx.setLineDash([]); cx.globalAlpha = 1; cx.strokeStyle = sel.c; cx.lineWidth = 1.5 * px
    if (throughOn(cu)) for (const q of n.vias) { cx.beginPath(); cx.arc(q[0], q[1], Math.max(q[2] / 2, 2 * px), 0, 7); cx.stroke() }
    for (const d of n.pins) { if (!padOn(cu, d.L)) continue; cx.stroke(P.pad.get(d)!); if (k * Math.min(d.w, d.h) < 5) { cx.beginPath(); cx.arc(d.x, d.y, 3 * px, 0, 7); cx.stroke() } }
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

/** One copper layer on its own, for the 3D stack-up: a see-through sheet with that layer's copper areas, tracks and pads,
 *  the through-hole pads and vias that pass through it, and the chosen signals in their colours. */
export function paintLayer(cx: CanvasRenderingContext2D, m: Model, v: Viewport, L: number, sel: Selected[], label: string, has = true) {
  const P = paths(m), { W, H, k } = v
  cx.setTransform(1, 0, 0, 1, 0, 0); cx.clearRect(0, 0, W, H)
  cx.setTransform(k * v.sx, 0, 0, k, v.ox, v.oy); cx.lineCap = cx.lineJoin = 'round'
  cx.fillStyle = pal.mask; cx.globalAlpha = pal.board ? SHEET : 0.35; if (pal.board) cx.fill(P.face, 'evenodd'); else cx.fill(P.edge); cx.globalAlpha = 1; cx.strokeStyle = pal.edge; cx.lineWidth = 2 / k; cx.stroke(P.edge)
  cx.setTransform(1, 0, 0, 1, 0, 0); cx.font = `600 ${Math.round(W / 40)}px system-ui`; cx.textBaseline = 'top'; cx.lineWidth = W / 300; cx.strokeStyle = pal.halo
  cx.fillStyle = has ? pal.text : pal.noteOther; cx.strokeText(label, W / 60, W / 60); cx.fillText(label, W / 60, W / 60)
  if (!has) return   // nothing about this layer is in the data: its outline and its name only
  cx.setTransform(k * v.sx, 0, 0, k, v.ox, v.oy)
  const dim = sel.length ? 0.45 : 1
  const cu = onSheet(pal.copper[L], pal, 2); cx.fillStyle = cu; cx.globalAlpha = 0.3 * dim; cx.fill(P.pour[L])
  cx.strokeStyle = cu; cx.globalAlpha = 0.95 * dim
  for (const w in P.tracks[L]) { cx.lineWidth = Math.max(+w, 0.6 / k); cx.stroke(P.tracks[L][w]) }
  cx.fillStyle = pal.padTh; cx.fill(P.pads[2]); cx.fill(P.via)
  if (L < 2) { cx.fillStyle = L ? pal.padBot : pal.padTop; cx.fill(P.pads[L]) }
  cx.globalAlpha = 1
  for (const s of sel) {
    const c = onSheet(s.c, pal)
    const np = P.net[s.n]
    for (const [l, p] of np.poly) if (l === L) { cx.fillStyle = c; cx.globalAlpha = 0.3; cx.fill(p); cx.globalAlpha = 1 }
    cx.strokeStyle = c; for (const w in np.t[L]) { cx.lineWidth = Math.max(+w, 2 / k); cx.stroke(np.t[L][w]) }
    cx.fillStyle = c
    for (const d of m.nets[s.n].pins) if (d.L === 2 || d.L === L) cx.fill(P.pad.get(d)!)
    for (const q of m.nets[s.n].vias) { cx.beginPath(); cx.arc(q[0], q[1], Math.max(q[2] / 2, 2 / k), 0, 7); cx.fill() }
  }
}
