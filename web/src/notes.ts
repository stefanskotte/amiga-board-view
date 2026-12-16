import type { Model } from './model'
import type { Viewport } from './view'

/** Where a note sits: on a pin, on a part, or anywhere on the board (board units, 0.01 mm). */
export type Anchor = { kind: 'pin'; part: string; pin: string } | { kind: 'part'; part: string } | { kind: 'board'; x: number; y: number }
/** A bench note: the person's own record, never part of the board data. t: last edit, ms since 1970. */
export interface Note { id: string; at: Anchor; text: string; t: number }
/** A named set of notes, for example one repair. It can be exported, sent to someone, worked on there and sent back. */
export interface Overlay { id: string; title: string; created: number; notes: Note[] }
export interface NoteFile { app: 'amiga-board-view'; kind: 'notes'; version: 1; board: string; overlay: { id: string; title: string; created: number }; notes: Note[] }
export interface KV { getItem(k: string): string | null; setItem(k: string, v: string): void }
export interface ImportResult { overlay: string; added: number; updated: number; kept: number; skipped?: number }

export const MAX_TEXT = 4000
export const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8)
const NOT_NOTES = 'This is not a notes file from Amiga Board View.'

function valid(n: unknown): n is Note {
  const o = n as Note, a = o?.at as Record<string, unknown> | undefined
  if (!o || typeof o.id !== 'string' || !o.id || typeof o.text !== 'string' || typeof o.t !== 'number' || !a) return false
  if (a.kind === 'pin') return typeof a.part === 'string' && typeof a.pin === 'string'
  if (a.kind === 'part') return typeof a.part === 'string'
  if (a.kind === 'board') return Number.isFinite(a.x) && Number.isFinite(a.y)
  return false
}
const same = (a: Anchor, b: Anchor) => a.kind === b.kind && (a.kind === 'board' ? false
  : a.part === (b as { part: string }).part && (a.kind === 'part' || a.pin === (b as { pin: string }).pin))
const clip = (n: Note): Note => ({ id: n.id, at: n.at, text: n.text.slice(0, MAX_TEXT), t: n.t })

/** The note overlays of one board, kept in the browser (localStorage). Without storage they live until the page closes.
 *  New notes go into the active overlay. */
export class Notes {
  private sets: Overlay[] = []
  private act = ''
  saved: boolean
  constructor(readonly board: string, private kv: KV | null) {
    this.saved = !!kv
    try {
      const t = kv?.getItem(this.key)
      if (t) {
        const d = JSON.parse(t) as { active: string; overlays: Overlay[] }
        this.sets = d.overlays.filter(o => o && typeof o.id === 'string' && typeof o.title === 'string' && Array.isArray(o.notes))
          .map(o => ({ id: o.id, title: o.title, created: +o.created || 0, notes: o.notes.filter(valid).map(clip) }))
        this.act = d.active
      }
    } catch { this.sets = [] }
    if (!this.sets.length) this.sets = [{ id: newId(), title: 'My notes', created: Date.now(), notes: [] }]
    if (!this.sets.some(o => o.id === this.act)) this.act = this.sets[0].id
  }
  private get key() { return 'abv-notes:' + this.board }
  private persist() {
    if (!this.kv) return
    try { this.kv.setItem(this.key, JSON.stringify({ active: this.act, overlays: this.sets })); this.saved = true } catch { this.saved = false }
  }
  overlays(): Overlay[] { return this.sets }
  get active(): Overlay { return this.sets.find(o => o.id === this.act)! }
  setActive(id: string) { if (this.sets.some(o => o.id === id)) { this.act = id; this.persist() } }
  create(title: string): Overlay { const o = { id: newId(), title, created: Date.now(), notes: [] }; this.sets.push(o); this.act = o.id; this.persist(); return o }
  rename(id: string, title: string) { const o = this.sets.find(x => x.id === id); if (o && title.trim()) { o.title = title.trim(); this.persist() } }
  removeOverlay(id: string) {
    if (this.sets.length < 2) return
    this.sets = this.sets.filter(o => o.id !== id); if (this.act === id) this.act = this.sets[0].id; this.persist()
  }
  /** Notes of the active overlay. */
  all(): Note[] { return [...this.active.notes] }
  /** Every note of every overlay, with its overlay. */
  everything(): [Note, Overlay][] { return this.sets.flatMap(o => o.notes.map((n): [Note, Overlay] => [n, o])) }
  find(a: Anchor): Note | undefined { return this.active.notes.find(n => same(n.at, a)) }
  /** Save into the overlay that holds the note already, else into the active one. */
  save(n: Note) {
    const o = this.sets.find(x => x.notes.some(y => y.id === n.id)) ?? this.active
    const i = o.notes.findIndex(x => x.id === n.id)
    if (i >= 0) o.notes[i] = clip(n); else o.notes.push(clip(n))
    this.persist()
  }
  remove(id: string) { for (const o of this.sets) o.notes = o.notes.filter(n => n.id !== id); this.persist() }
  exportFile(id: string): string {
    const o = this.sets.find(x => x.id === id) ?? this.active
    const f: NoteFile = { app: 'amiga-board-view', kind: 'notes', version: 1, board: this.board, overlay: { id: o.id, title: o.title, created: o.created }, notes: o.notes }
    return JSON.stringify(f, null, 1)
  }
  /** Bring in an exported overlay. A new one is added under its own title; the same overlay coming back is merged,
   *  keeping the newer edit of each note. Malformed notes are skipped, never repaired. The imported overlay becomes active. */
  import(text: string): ImportResult {
    let f: NoteFile
    try { f = JSON.parse(text) } catch { throw new Error(NOT_NOTES) }
    if (!f || f.app !== 'amiga-board-view' || f.kind !== 'notes' || !Array.isArray(f.notes) || typeof f.overlay?.id !== 'string') throw new Error(NOT_NOTES)
    if (f.board !== this.board) throw new Error(`These notes are for board ${f.board}. Open that board to import them.`)
    let o = this.sets.find(x => x.id === f.overlay.id)
    if (!o) { o = { id: f.overlay.id, title: String(f.overlay.title || 'Imported notes'), created: +f.overlay.created || Date.now(), notes: [] }; this.sets.push(o) }
    const r: ImportResult = { overlay: o.title, added: 0, updated: 0, kept: 0 }
    let skipped = 0
    for (const n of f.notes) {
      if (!valid(n)) { skipped++; continue }
      const i = o.notes.findIndex(x => x.id === n.id)
      if (i < 0) { o.notes.push(clip(n)); r.added++ }
      else if (n.t > o.notes[i].t) { o.notes[i] = clip(n); r.updated++ }
      else r.kept++
    }
    if (skipped) r.skipped = skipped
    this.act = o.id; this.persist()
    return r
  }
}

/** Where a note is drawn, in board units: a pin at its pad, a part at its top-right corner. Null when the pin or part is not on this board. */
export function where(n: Note, m: Model): [number, number] | null {
  const a = n.at
  if (a.kind === 'board') return [a.x, a.y]
  const p = m.parts.find(o => o.ref === a.part); if (!p) return null
  if (a.kind === 'part') return [p.bb[2], p.bb[1]]
  const d = p.pads.find(q => q.n === a.pin); return d ? [d.x, d.y] : null
}

export const label = (n: Note) => n.at.kind === 'pin' ? n.at.part + ' pin ' + n.at.pin : n.at.kind === 'part' ? n.at.part : 'On the board'

/** Pin and part notes sit just above and to the right of their point, so they don't cover the pin. In screen pixels. */
export const markerOffset = (n: Note): [number, number] => n.at.kind === 'board' ? [0, 0] : [8, -8]

/** The note whose marker is within tol pixels of (x, y). */
export function hitNote(placed: [Note, number, number, ...unknown[]][], v: Viewport, x: number, y: number, tol = 10): Note | null {
  let best: Note | null = null, bd = tol
  for (const [n, bx, by] of placed) { const [X, Y] = v.toScreen(bx, by), [ox, oy] = markerOffset(n), e = Math.hypot(X + ox - x, Y + oy - y); if (e <= bd) { bd = e; best = n } }
  return best
}
