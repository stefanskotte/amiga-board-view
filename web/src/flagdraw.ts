/* Drawing note flags (layout in flags.ts): a pennant with a flag icon and a short label on a thin stem, whose foot is a
   ring on the exact point the note is attached to. The theme's note colours, or the note's own colour (colour.ts);
   imported notes with no colour white with a grey edge, with a colour in it with a grey edge; a note on a face turned
   away drawn outlined and dashed. A status keeps its own sign in place of the flag icon, ringed in the label colour, so
   a red note with no status never reads as Bad. All in screen pixels, so they are the same size at every zoom. */
import type { Flag } from './flags'
import { pal } from './theme'
import { drawStatus } from './status'
import type { Status } from './notes'
import { flagColours, type Colour } from './colour'

export const FLAG_FONT = '600 12px system-ui'

function icon(cx: CanvasRenderingContext2D, x: number, y: number, c: string) {
  cx.strokeStyle = c; cx.fillStyle = c; cx.lineWidth = 1.5
  cx.beginPath(); cx.moveTo(x, y - 6); cx.lineTo(x, y + 6); cx.stroke()
  cx.beginPath(); cx.moveTo(x + 0.5, y - 6); cx.lineTo(x + 8, y - 3.5); cx.lineTo(x + 0.5, y - 1); cx.closePath(); cx.fill()
}

/** Draw the flags. hot: the cluster key under the pointer; sel: the note open in a card. */
export function drawFlags(cx: CanvasRenderingContext2D, L: Flag[], hot: string | null, sel: string | null) {
  cx.save(); cx.setLineDash([]); cx.globalAlpha = 1; cx.font = FLAG_FONT; cx.textBaseline = 'middle'; cx.textAlign = 'left'
  for (const f of L) {
    const col = f.colour ? flagColours(f.colour as Colour, pal) : null
    const bg = col ? col.fill : f.mine ? pal.note : pal.bg, ink = col ? col.ink : f.mine ? pal.noteInk : pal.text
    const edge = !f.mine ? pal.noteOther : col ? col.edge : pal.halo, stem = col ? col.fill : f.mine ? pal.note : pal.noteOther
    const isHot = f.key === hot, isSel = !!sel && f.ids.includes(sel)
    // the stem and the ring on the point it is attached to
    if (!f.fan) {
      cx.lineWidth = 4; cx.strokeStyle = pal.halo; cx.globalAlpha = 0.6
      cx.beginPath(); cx.moveTo(f.x, f.b); cx.lineTo(f.x, f.y - 3); cx.stroke(); cx.globalAlpha = 1
      cx.lineWidth = 2; cx.strokeStyle = stem
      cx.beginPath(); cx.moveTo(f.x, f.b); cx.lineTo(f.x, f.y - 3); cx.stroke()
      cx.beginPath(); cx.arc(f.x, f.y, 3.5, 0, 7); cx.fillStyle = pal.halo; cx.fill(); cx.lineWidth = 2; cx.stroke()
      if (col) { cx.beginPath(); cx.arc(f.x, f.y, 5.5, 0, 7); cx.lineWidth = 1; cx.strokeStyle = col.edge; cx.stroke() }
    }
    if (f.count > 1) {   // a stack: a second pennant peeking out behind
      cx.fillStyle = bg; cx.strokeStyle = edge; cx.lineWidth = 1
      cx.beginPath(); cx.roundRect(f.l + 3, f.t - 3, f.r - f.l, f.b - f.t, 5); cx.fill(); cx.stroke()
    }
    cx.globalAlpha = f.far ? 0.75 : 1
    cx.fillStyle = f.far ? pal.bg : bg; cx.strokeStyle = isSel || isHot ? pal.hot : f.far && col ? col.fill : edge; cx.lineWidth = isSel ? 3 : isHot ? 2 : 1.25
    if (f.far) cx.setLineDash([4, 3])
    cx.beginPath(); cx.roundRect(f.l, f.t, f.r - f.l, f.b - f.t, 5); cx.fill(); cx.stroke(); cx.setLineDash([])
    const c = f.far ? pal.text : ink, my = (f.t + f.b) / 2
    if (f.status) drawStatus(cx, f.status as Status, f.l + 10, my, 6.5, col && !f.far ? col.ink : pal.halo); else icon(cx, f.l + 7, my, c)
    if (f.label) { cx.fillStyle = c; cx.fillText(f.label, f.l + 22, my + 0.5) }
    cx.globalAlpha = 1
  }
  cx.restore()
}

/** A flag being dragged: the flag at the pointer, what it will attach to outlined (ring, or a part's box), and a label. */
export function drawDrag(cx: CanvasRenderingContext2D, p: [number, number], label: string, ring: [number, number] | null, box: [number, number, number, number] | null) {
  cx.save(); cx.setLineDash([]); cx.font = FLAG_FONT; cx.textBaseline = 'middle'
  cx.strokeStyle = pal.hot; cx.lineWidth = 2.5
  if (box) { cx.setLineDash([5, 3]); cx.strokeRect(box[0] - 4, box[1] - 4, box[2] - box[0] + 8, box[3] - box[1] + 8); cx.setLineDash([]) }
  if (ring) { cx.beginPath(); cx.arc(ring[0], ring[1], 10, 0, 7); cx.stroke() }
  const [x, y] = p
  cx.lineWidth = 2; cx.strokeStyle = pal.hot; cx.beginPath(); cx.moveTo(x, y - 28); cx.lineTo(x, y); cx.stroke()
  cx.fillStyle = pal.hot; cx.beginPath(); cx.roundRect(x - 1, y - 49, 22, 21, 5); cx.fill(); icon(cx, x + 6, y - 38.5, pal.bg)
  const w = cx.measureText(label).width + 14, lx = x + 26, ly = y - 49
  cx.fillStyle = pal.bg; cx.strokeStyle = pal.hot; cx.lineWidth = 1.5
  cx.beginPath(); cx.roundRect(lx, ly, w, 21, 5); cx.fill(); cx.stroke()
  cx.fillStyle = pal.text; cx.textAlign = 'left'; cx.fillText(label, lx + 7, ly + 11)
  cx.restore()
}
