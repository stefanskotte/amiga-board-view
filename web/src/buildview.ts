/* Build mode on the board: the open group stands out so it cannot be missed. The rest fades, every part of the group is
   filled and at least 16 px across, parts still to place are drawn last, the chosen part gets crosshairs and a pulse,
   parts off screen get an arrow on the edge, and a bar counts the ones on the other side. */
import type { Model, PartM } from './model'
import type { Viewport } from './view'
import { drawOrder } from './build'
import { pal } from './theme'

/** refs: the open group (null: none open). pulse: when the chosen part was chosen, in performance.now() ms. */
export interface BuildDraw { refs: Set<string> | null; placed: Set<string>; chosen: string | null; pulse: number | null; cover?: [number, number] }

/** The other-side bar's screen box from the last paint, for clicks; null when not shown. Arrows drawn, for checks. */
export let buildBar: [number, number, number, number] | null = null
export let buildArrows = 0

const PULSE = 1500

/** Where an arrow for a point off screen goes: clamped inside the view by m, and the angle it points at. */
export function edgePoint(x: number, y: number, W: number, H: number, m = 18): [number, number, number] {
  const ex = Math.max(m, Math.min(W - m, x)), ey = Math.max(m, Math.min(H - m, y))
  return [ex, ey, Math.atan2(y - ey, x - ex)]
}

/** A screen box grown to at least min across, around its centre. */
export function minBox(l: number, t: number, r: number, b: number, min = 16): [number, number, number, number] {
  if (r - l < min) { const c = (l + r) / 2; l = c - min / 2; r = c + min / 2 }
  if (b - t < min) { const c = (t + b) / 2; t = c - min / 2; b = c + min / 2 }
  return [l, t, r, b]
}

/** Arrows closer than gap on the edge become one, at their mean, with a count: [x, y, angle, n]. */
export function clusterArrows(a: [number, number, number][], gap = 24): [number, number, number, number][] {
  const out: [number, number, number, number][] = []
  for (const [x, y, ang] of a) {
    const c = out.find(o => Math.hypot(o[0] - x, o[1] - y) < gap)
    if (c) { const n = c[3] + 1; c[0] = (c[0] * c[3] + x) / n; c[1] = (c[1] * c[3] + y) / n; c[2] = ang; c[3] = n }
    else out.push([x, y, ang, 1])
  }
  return out
}

const visible = (o: PartM, side: 0 | 1) => o.th || o.side === side
function screenBox(v: Viewport, o: PartM) {
  const a = v.toScreen(o.bb[0], o.bb[1]), b = v.toScreen(o.bb[2], o.bb[3])
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])] as const
}

/** Draws over the board in screen pixels. Returns true while the pulse still runs. */
export function drawBuild(cx: CanvasRenderingContext2D, m: Model, v: Viewport, d: BuildDraw, dpr: number): boolean {
  const [cw, ch] = d.cover ?? [0, 0], W = v.W - cw, H = v.H - ch   // the free area: the panel or sheet counts as off screen
  buildBar = null; buildArrows = 0
  cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.setLineDash([]); cx.textAlign = 'center'; cx.textBaseline = 'middle'
  if (!d.refs) {   // no group open: placed parts are faintly grey, so progress shows at a glance
    cx.fillStyle = pal.noteOther; cx.globalAlpha = 0.35
    for (const o of m.parts) if (d.placed.has(o.ref) && visible(o, v.side)) { const [l, t, r, b] = minBox(...screenBox(v, o), 6); cx.fillRect(l, t, r - l, b - t) }
    cx.globalAlpha = 1; return false
  }
  const C = pal.sel[0], group = m.parts.filter(o => d.refs!.has(o.ref))
  cx.globalAlpha = 0.78; cx.fillStyle = pal.bg; cx.fillRect(0, 0, W, H); cx.globalAlpha = 1
  const here = drawOrder(group.filter(o => visible(o, v.side)), d.placed)
  const there = group.filter(o => !visible(o, v.side) && !d.placed.has(o.ref)).length
  const labs: number[][] = [], arrows: [number, number, number][] = []
  let chosen: readonly [number, number, number, number] | null = null
  cx.font = '700 12px system-ui'
  for (const o of here) {
    const done = d.placed.has(o.ref), [l0, t0, r0, b0] = screenBox(v, o), mx = (l0 + r0) / 2, my = (t0 + b0) / 2
    if (r0 < 0 || b0 < 0 || l0 > W || t0 > H) {
      if (done) continue
      arrows.push(edgePoint(mx, my, W, H)); buildArrows++
      continue
    }
    const [l, t, r, b] = minBox(l0, t0, r0, b0), big = Math.min(r0 - l0, b0 - t0) > 32   // big enough to see its pads: see-through, so pin 1 and polarity show
    cx.fillStyle = done ? pal.noteOther : C; cx.globalAlpha = big ? (done ? 0.25 : 0.3) : done ? 0.55 : 0.92
    cx.beginPath(); cx.roundRect(l - 3, t - 3, r - l + 6, b - t + 6, 4); cx.fill(); cx.globalAlpha = 1
    cx.lineWidth = o.ref === d.chosen ? 3 : big ? 2.5 : 1.5; cx.strokeStyle = big && !done ? C : done ? pal.bg : pal.text; cx.stroke()
    if (big) { cx.lineWidth = 1; cx.strokeStyle = pal.text; cx.stroke() }
    const lab = done ? '✓ ' + o.ref : o.ref, lw = cx.measureText(lab).width / 2 + 2, box = [mx - lw, b + 6, mx + lw, b + 20]
    if (o.ref === d.chosen || !labs.some(q => box[0] < q[2] && q[0] < box[2] && box[1] < q[3] && q[1] < box[3])) {   // a crowded label waits for zoom
      labs.push(box); cx.lineWidth = 3; cx.strokeStyle = pal.halo; cx.fillStyle = pal.text; cx.strokeText(lab, mx, b + 13); cx.fillText(lab, mx, b + 13)
    }
    if (o.ref === d.chosen) {   // a second ring sets it apart from close neighbours
      chosen = [l, t, r, b]; cx.lineWidth = 2; cx.strokeStyle = pal.text
      cx.beginPath(); cx.roundRect(l - 8, t - 8, r - l + 16, b - t + 16, 7); cx.stroke()
    }
  }
  for (const [ex, ey, ang, n] of clusterArrows(arrows)) {   // an arrow on the edge pointing at parts off screen; a number when several
    cx.save(); cx.translate(ex, ey); cx.rotate(ang); cx.fillStyle = C; cx.strokeStyle = pal.halo; cx.lineWidth = 2
    cx.beginPath(); cx.moveTo(16, 0); cx.lineTo(-10, -12); cx.lineTo(-4, 0); cx.lineTo(-10, 12); cx.closePath(); cx.stroke(); cx.fill(); cx.restore()
    if (n > 1) { cx.font = '700 11px system-ui'; cx.textAlign = 'center'; cx.lineWidth = 3; cx.strokeStyle = pal.halo; cx.fillStyle = pal.text; const tx = ex - Math.cos(ang) * 22, ty = ey - Math.sin(ang) * 22; cx.strokeText(String(n), tx, ty); cx.fillText(String(n), tx, ty) }
  }
  let again = false
  if (chosen) {
    const [l, t, r, b] = chosen, mx = (l + r) / 2, my = (t + b) / 2
    cx.strokeStyle = C; cx.lineWidth = 1.5; cx.setLineDash([8, 6]); cx.beginPath()
    cx.moveTo(0, my); cx.lineTo(l - 10, my); cx.moveTo(r + 10, my); cx.lineTo(W, my)
    cx.moveTo(mx, 0); cx.lineTo(mx, t - 10); cx.moveTo(mx, b + 24); cx.lineTo(mx, H); cx.stroke(); cx.setLineDash([])
    const age = d.pulse == null ? PULSE : performance.now() - d.pulse
    if (age < PULSE) {   // three rings growing out of the part
      const f = (age % (PULSE / 3)) / (PULSE / 3), e = 4 + f * 26
      cx.strokeStyle = pal.text; cx.lineWidth = 3; cx.globalAlpha = 1 - f
      cx.beginPath(); cx.roundRect(l - e, t - e, r - l + 2 * e, b - t + 2 * e, 6); cx.stroke(); cx.globalAlpha = 1
      again = true
    }
  }
  if (there) {
    const txt = there + ' more on the ' + (v.side ? 'top' : 'bottom') + ': flip to see'
    cx.font = '600 13px system-ui'; cx.textAlign = 'left'; const w = cx.measureText(txt).width + 16
    const y = H - 40   // above a phone's bottom sheet
    buildBar = [10, y, 10 + w, y + 28]
    cx.fillStyle = C; cx.beginPath(); cx.roundRect(10, y, w, 28, 6); cx.fill(); cx.fillStyle = pal.bg; cx.fillText(txt, 18, y + 14)
  }
  return again
}
