/** The start page's board drawing: reading the small previews tools/preview.py writes (data/preview/<id>.json), and
 *  drawing one on a canvas in the theme's colours, with one signal traced as dashes flowing out from where it starts. */
import type { Palette } from './theme'

/** Polylines are packed as text (see tools/preview.py): [width class, packed lines] per width, per side. */
export interface Preview {
  format: 1; id: string
  /** Size in preview pixels; a tall board is turned a quarter so it fills the landscape box. */
  w: number; h: number; turned: boolean
  parts: number; nets: number
  /** The board edge: [x0, y0, dx1, dy1, ...] per line. */
  outline: number[][]
  top: [number, string][]; bottom: [number, string][]
  /** Pads by side (0 top, 1 bottom, 2 through-hole), size in pixels and shape (0 rectangle, 1 round), centres packed one point a line. */
  pads: [number, number, number, 0 | 1, string][]
  trace?: Trace
}
/** The traced signal: where it starts, its other pads, and its route as [distance from the start, x0, y0, dx1, dy1, ...]. */
export interface Trace { net: string; ref: string; pin: string; word: 'pin' | 'pad'; more: number; start: [number, number]; pads: number[]; route: number[][] }

const ABC = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_'
const VAL = new Map([...ABC].map((c, i) => [c, i]))

/** The integers in a packed string: five bits a character, low bits first, signs folded in (0, -1, 1, -2 as 0, 1, 2, 3). */
export function unpack(s: string): number[] {
  const out: number[] = []
  let z = 0, sh = 0
  for (const ch of s) {
    const v = VAL.get(ch)
    if (v === undefined) throw new Error(`not a packed number: ${ch}`)
    if (v >= 32) { z += (v - 32) * 2 ** sh; sh += 5; continue }
    z += v * 2 ** sh; out.push(z % 2 ? -(z + 1) / 2 : z / 2); z = sh = 0
  }
  return out
}

/** Packed polylines as flat lists of absolute points [x0, y0, x1, y1, ...]. */
export function lines(s: string): number[][] {
  const v = unpack(s), out: number[][] = []
  let i = 0, px = 0, py = 0
  while (i < v.length) {
    const n = v[i]; let x = px + v[i + 1], y = py + v[i + 2]; i += 3; px = x; py = y
    const l = [x, y]
    for (let j = 1; j < n; j++) { x += v[i]; y += v[i + 1]; i += 2; l.push(x, y) }
    out.push(l)
  }
  return out
}

/** A line of steps [x0, y0, dx1, dy1, ...] as absolute points. */
export function absolute(a: number[], from = 0): number[] {
  const out = [a[from], a[from + 1]]
  for (let i = from + 2; i < a.length; i += 2) out.push(out[out.length - 2] + a[i], out[out.length - 1] + a[i + 1])
  return out
}

/** Scale and offset that fit a w x h drawing centred in a W x H box, leaving margin all round. */
export function fit(w: number, h: number, W: number, H: number, margin = 10) {
  const k = Math.max(0.01, Math.min((W - 2 * margin) / Math.max(1, w), (H - 2 * margin) / Math.max(1, h)))
  return { k, ox: (W - w * k) / 2, oy: (H - h * k) / 2 }
}

const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? '' : 's'}`
/** "Tracing _RST: from U1 pin 18 to 6 more pads." */
export const caption = (t: Trace) => `Tracing ${t.net}: from ${t.ref} ${t.word} ${t.pin} to ${plural(t.more, 'more pad')}.`
/** What a screen reader hears for the drawing. */
export function labelFor(name: string, p: Preview | null): string {
  if (!p) return `${name}: drawing of the board`
  const t = p.trace
  return `${name}: drawing of the board's copper` + (t ? `, tracing the signal ${t.net} from ${t.ref} ${t.word} ${t.pin} to ${plural(t.more, 'more pad')}` : '')
}
/** "445 parts · 260 nets" */
export const counts = (p: Preview) => `${plural(p.parts, 'part')} · ${plural(p.nets, 'net')}`

/** The parts of a preview drawn once per board, theme and size; built lazily and kept. */
interface Shapes { top: [number, Path2D][]; bottom: [number, Path2D][]; pads: [number, Path2D][]; edge: Path2D; route: [number, number[]][]; length: number }
const shapes = new WeakMap<Preview, Shapes>()
function shapesOf(p: Preview): Shapes {
  let s = shapes.get(p); if (s) return s
  const poly = (l: number[]) => { const q = new Path2D(); q.moveTo(l[0], l[1]); for (let i = 2; i < l.length; i += 2) q.lineTo(l[i], l[i + 1]); return q }
  const side = (g: [number, string][]) => g.map(([w, str]) => { const q = new Path2D(); for (const l of lines(str)) q.addPath(poly(l)); return [w, q] as [number, Path2D] })
  const pads: [number, Path2D][] = p.pads.map(([L, w, h, round, str]) => {
    const q = new Path2D()
    for (const l of lines(str)) if (round) q.roundRect(l[0] - w / 2, l[1] - h / 2, w, h, Math.min(w, h) / 2); else q.rect(l[0] - w / 2, l[1] - h / 2, w, h)
    return [L, q]
  })
  const edge = new Path2D(); for (const o of p.outline) edge.addPath(poly(absolute(o)))
  const route: [number, number[]][] = (p.trace?.route ?? []).map(r => [r[0], absolute(r, 1)])
  let length = 0
  for (const [d, l] of route) { let s2 = d; for (let i = 2; i < l.length; i += 2) s2 += Math.hypot(l[i] - l[i - 2], l[i + 1] - l[i - 1]); length = Math.max(length, s2) }
  s = { top: side(p.top), bottom: side(p.bottom), pads, edge, route, length }
  shapes.set(p, s); return s
}

/** The board: edge, bottom copper under top copper, then pads. Drawn in CSS pixels on a canvas scaled by dpr. */
export function drawBoard(cx: CanvasRenderingContext2D, p: Preview, pal: Palette, W: number, H: number, dpr: number) {
  const S = shapesOf(p), { k, ox, oy } = fit(p.w, p.h, W, H)
  cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.globalAlpha = 1; cx.fillStyle = pal.bg; cx.fillRect(0, 0, W, H)
  cx.setTransform(dpr * k, 0, 0, dpr * k, dpr * ox, dpr * oy); cx.lineCap = cx.lineJoin = 'round'
  const px = 1 / k   // one CSS pixel in preview units
  cx.fillStyle = pal.edge; cx.globalAlpha = 0.07; cx.fill(S.edge, 'evenodd')
  cx.globalAlpha = 1; cx.strokeStyle = pal.edge; cx.lineWidth = 1.2 * px; cx.stroke(S.edge)
  const copper = (g: [number, Path2D][], c: string, a: number) => {
    cx.strokeStyle = c; cx.globalAlpha = a
    for (const [w, q] of g) { cx.lineWidth = w <= 1 ? 0.8 * px : w; cx.stroke(q) }
  }
  const dim = p.trace ? 0.6 : 1   // faded under a traced signal, as the board view fades under a followed one
  copper(S.bottom, pal.copper[1], 0.6 * dim)
  copper(S.top, pal.copper[0], 0.9 * dim)
  for (const [L, q] of S.pads) { cx.fillStyle = L === 2 ? pal.padTh : L ? pal.padBot : pal.padTop; cx.globalAlpha = (L === 1 ? 0.55 : 0.75) * dim; cx.fill(q) }
  cx.globalAlpha = 1
}

/** Pixels a second the dashes flow at. */
export const SPEED = 28
/** The traced signal over the board: its route with dashes flowing out from the start pad, its pads pulsing.
 *  t in seconds; null draws it still. */
export function drawTrace(cx: CanvasRenderingContext2D, p: Preview, pal: Palette, W: number, H: number, dpr: number, t: number | null) {
  const tr = p.trace; if (!tr) return
  const S = shapesOf(p), { k, ox, oy } = fit(p.w, p.h, W, H), c = pal.sel[0]
  const X = (x: number) => ox + x * k, Y = (y: number) => oy + y * k
  cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.lineCap = cx.lineJoin = 'round'
  const path = (l: number[]) => { cx.beginPath(); cx.moveTo(X(l[0]), Y(l[1])); for (let i = 2; i < l.length; i += 2) cx.lineTo(X(l[i]), Y(l[i + 1])) }
  cx.setLineDash([])
  for (const [w, col, a] of [[5, pal.bg, 0.7], [4, c, 0.3]] as const) {   // a dark edge so it reads over dense copper, then a glow
    cx.strokeStyle = col; cx.globalAlpha = a; cx.lineWidth = w
    for (const [, l] of S.route) { path(l); cx.stroke() }
  }
  cx.globalAlpha = 1; cx.strokeStyle = c; cx.lineWidth = 1.8; cx.setLineDash([7, 5])
  const run = (t ?? 0) * SPEED
  for (const [d, l] of S.route) { cx.lineDashOffset = d * k - run; path(l); cx.stroke() }
  cx.setLineDash([])
  const pulse = t === null ? 1 : 0.55 + 0.45 * Math.sin(t * 3.2)
  cx.strokeStyle = c; cx.lineWidth = 1.6
  for (let i = 0; i < tr.pads.length; i += 2) {
    cx.globalAlpha = pulse; cx.beginPath(); cx.arc(X(tr.pads[i]), Y(tr.pads[i + 1]), 3.5 + (1 - pulse) * 2, 0, 7); cx.stroke()
  }
  const [sx, sy] = tr.start
  cx.globalAlpha = 1; cx.fillStyle = pal.bg; cx.beginPath(); cx.arc(X(sx), Y(sy), 6, 0, 7); cx.fill()
  cx.fillStyle = c; cx.beginPath(); cx.arc(X(sx), Y(sy), 4, 0, 7); cx.fill()
  cx.globalAlpha = 1
}
