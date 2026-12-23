/** The visitor's own notes as context for their model: only when they tick the box, and only those of the open project. */
import type { Model } from '../model'
import { where, type Note, type Overlay } from '../notes'
import { STATUS } from '../status'

export const MAX_SENT = 20_000, MAX_EACH = 600
/** The notes that go along: the project's own, and those of imported sets that are not switched off. */
export const shareable = (all: [Note, Overlay][], mine: string): [Note, Overlay][] => all.filter(([n, o]) => (o.id === mine || !o.hidden) && (n.text.trim() || n.status))

/** The part a spot on the board is on or closest to: where it is, not what it is connected to. */
function nearest(x: number, y: number, m: Model): string | null {
  let best: string | null = null, d = Infinity
  for (const p of m.parts) { const [a, b, c, e] = p.bb, q = Math.hypot(Math.max(a - x, 0, x - c), Math.max(b - y, 0, y - e)); if (q < d) { d = q; best = p.ref } }
  return best
}
/** One line of JSON a note, newest first, up to MAX_SENT characters. A "<" is escaped, so no note can end the block it is in. */
export function notesText(list: [Note, Overlay][], mine: string, board: string, m: Model): { text: string; sent: number } {
  const lines: string[] = []; let size = 0
  for (const [n, o] of [...list].sort((a, b) => b[0].t - a[0].t)) {
    const a = n.at, t = n.text.trim(), near = a.kind === 'board' ? nearest(a.x, a.y, m) : null
    const l = JSON.stringify({
      at: a.kind === 'pin' ? `${a.part}.${a.pin}` : a.kind === 'part' ? a.part : near ? `a spot on the board, nearest part ${near}` : 'a spot on the board',
      ...where(n, m) ? {} : { not_on_this_board: true }, ...n.status ? { mark: STATUS[n.status].word } : {}, ...t ? { text: t.length > MAX_EACH ? t.slice(0, MAX_EACH) + '… (cut)' : t } : {},
      edited: new Date(n.t).toISOString().slice(0, 10), ...o.id === mine ? {} : { from: o.title },
    }).replaceAll('<', '\\u003c')
    if (size + l.length > MAX_SENT) break
    lines.push(l); size += l.length + 1
  }
  const left = list.length - lines.length
  return { sent: lines.length, text: `<notes>The person's own notes on the board with id ${board}, as they stand now; these replace any sent before.${left ? ` ${left} older ones did not fit; say so if it matters.` : ''}\n${lines.join('\n') || 'There are none.'}</notes>` }
}
const GONE = '<notes>The person does not share notes for the board that is open now. Leave out any sent before: they are withdrawn, or belong to another physical board.</notes>'
/** What to send with a question, given what the talk has already: the notes when they are new or changed, a word when they
 *  no longer count, else nothing. now: the notes as text, or null when they are not shared. */
export const notesFor = (now: string | null, before: string): string => now === null ? (before && before !== GONE ? GONE : '') : now === before ? '' : now
