/* Quick notes at the pointer (design 2026-12-19-quick-notes-design.md): what a note is attached to, and the words that
   say so on the card, on the flag and while a flag is dragged. */
import { netText } from './names'
import type { Model, PadM, PartM } from './model'
import type { Anchor, Note } from './notes'

/** What is under the pointer: a pad, a part's body, and the board point there (null off the board). */
export interface Under { pad: PadM | null; part: PartM | null; spot: [number, number] | null }

/** The note's attachment: the pin, the part (its body, or Shift on a pin) or a board spot (Alt, or nothing else there). */
export function anchorOf(u: Under, mod: { shift?: boolean; alt?: boolean }): Anchor | null {
  if (mod.alt) { const s = u.spot ?? (u.pad ? [u.pad.x, u.pad.y] : null); return s ? { kind: 'board', x: Math.round(s[0]), y: Math.round(s[1]) } : null }
  if (u.pad) return mod.shift ? { kind: 'part', part: u.pad.part.ref } : { kind: 'pin', part: u.pad.part.ref, pin: u.pad.n }
  if (u.part) return { kind: 'part', part: u.part.ref }
  return u.spot ? { kind: 'board', x: Math.round(u.spot[0]), y: Math.round(u.spot[1]) } : null
}

/** The part whose box is closest to a board point. */
export function nearest(m: Model, x: number, y: number): PartM | null {
  let best: PartM | null = null, bd = Infinity
  for (const o of m.parts) {
    const q = o.bb, dx = Math.max(q[0] - x, 0, x - q[2]), dy = Math.max(q[1] - y, 0, y - q[3]), d = Math.hypot(dx, dy)
    if (d < bd) { bd = d; best = o }
  }
  return best
}

const what = (a: Anchor, m: Model) => a.kind === 'pin' ? `${a.part} ${m.pin} ${a.pin}` : a.kind === 'part' ? a.part : 'a board spot'
/** The card's title and the grey words after it: the signal of a pin, the value of a part, the part nearest a spot. */
export function cardTitle(a: Anchor, m: Model): [string, string] {
  if (a.kind === 'board') { const o = nearest(m, a.x, a.y); return ['Note on a board spot', o ? 'near ' + o.ref : ''] }
  const o = m.parts.find(p => p.ref === a.part)
  if (a.kind === 'part') return ['Note on ' + a.part, o?.val ?? '']
  const d = o?.pads.find(q => q.n === a.pin)
  return ['Note on ' + what(a, m), !d ? 'not on this board' : d.net >= 0 ? netText(m.data, d.net) : 'no known connection']
}
/** What a dragged flag will be attached to when it is let go. */
export const dropLabel = (a: Anchor, m: Model) => '→ ' + (a.kind === 'board' ? 'board spot' : what(a, m))

/** The short label on a flag: the pin number, the part, or the first words of a spot note. */
export function flagLabel(n: Note): string {
  if (n.at.kind === 'pin') return n.at.pin
  if (n.at.kind === 'part') return n.at.part
  const t = n.text.split('\n')[0].trim(); return t.length > 19 ? t.slice(0, 18).trimEnd() + '…' : t
}

/** Whether a focused element takes typed keys itself, so the board's keys (N, 1 2 3, f, arrows) leave them alone.
    A switch, box or button just clicked does not: after clicking Parts, N still adds a note. A slider keeps its
    arrow keys only when `slider` is set. */
export function typesText(tag: string, type = '', slider = false): boolean {
  if (tag === 'TEXTAREA' || tag === 'SELECT') return true
  if (tag !== 'INPUT') return false
  const k = type.toLowerCase()
  if (k === 'range') return slider
  return !['checkbox', 'radio', 'button', 'submit', 'reset', 'color', 'file', 'image'].includes(k)
}

/** Touch: a finger held still this long on the board is a long-press (a quick note). */
export const LONG_PRESS_MS = 500
/** Whether a touch that went down at t0 and lifted at t1 (the events' own timeStamps, in ms) was a tap. A busy page can
 *  handle the lift of a short tap after its long-press timer has run; the timestamps still say it was a tap. */
export const wasTap = (t0: number, t1: number) => t1 - t0 < LONG_PRESS_MS
