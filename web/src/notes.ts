import type { Model } from './model'
import type { Viewport } from './view'

/** Where a note sits: on a pin, on a part, or anywhere on the board (board units, 0.01 mm). */
export type Anchor = { kind: 'pin'; part: string; pin: string } | { kind: 'part'; part: string } | { kind: 'board'; x: number; y: number }
/** A bench note: the person's own record, never part of the board data. t: last edit, ms since 1970. */
export interface Note { id: string; at: Anchor; text: string; t: number }
export interface NoteFile { app: 'amiga-board-view'; kind: 'notes'; version: 1; board: string; notes: Note[] }
export interface KV { getItem(k: string): string | null; setItem(k: string, v: string): void }
export interface ImportResult { added: number; updated: number; kept: number; skipped?: number }

export const MAX_TEXT = 4000
export const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8)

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

/** The notes of one board, kept in the browser (localStorage). Without storage they live until the page closes. */
export class Notes {
  private list: Note[] = []
  saved: boolean
  constructor(readonly board: string, private kv: KV | null) {
    this.saved = !!kv
    try { const t = kv?.getItem(this.key); if (t) this.list = (JSON.parse(t) as unknown[]).filter(valid) } catch { this.list = [] }
  }
  private get key() { return 'abv-notes:' + this.board }
  private persist() {
    if (!this.kv) return
    try { this.kv.setItem(this.key, JSON.stringify(this.list)); this.saved = true } catch { this.saved = false }
  }
  all(): Note[] { return [...this.list] }
  find(a: Anchor): Note | undefined { return this.list.find(n => same(n.at, a)) }
  save(n: Note) {
    const i = this.list.findIndex(x => x.id === n.id), v = { ...n, text: n.text.slice(0, MAX_TEXT) }
    if (i >= 0) this.list[i] = v; else this.list.push(v)
    this.persist()
  }
  remove(id: string) { this.list = this.list.filter(n => n.id !== id); this.persist() }
  exportFile(): string {
    const f: NoteFile = { app: 'amiga-board-view', kind: 'notes', version: 1, board: this.board, notes: this.list }
    return JSON.stringify(f, null, 1)
  }
  /** Merge a file from exportFile(). The same note in both keeps the newer edit; malformed notes are skipped, not repaired. */
  import(text: string): ImportResult {
    let f: NoteFile
    try { f = JSON.parse(text) } catch { throw new Error('This is not a notes file from Amiga Board View.') }
    if (!f || f.app !== 'amiga-board-view' || f.kind !== 'notes' || !Array.isArray(f.notes)) throw new Error('This is not a notes file from Amiga Board View.')
    if (f.board !== this.board) throw new Error(`These notes are for board ${f.board}. Open that board to import them.`)
    const r: ImportResult = { added: 0, updated: 0, kept: 0 }
    let skipped = 0
    for (const n of f.notes) {
      if (!valid(n)) { skipped++; continue }
      const i = this.list.findIndex(x => x.id === n.id)
      if (i < 0) { this.list.push({ ...n, text: n.text.slice(0, MAX_TEXT) }); r.added++ }
      else if (n.t > this.list[i].t) { this.list[i] = { ...n, text: n.text.slice(0, MAX_TEXT) }; r.updated++ }
      else r.kept++
    }
    if (skipped) r.skipped = skipped
    this.persist()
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

/** The note whose marker is within tol pixels of (x, y). */
export function hitNote(placed: [Note, number, number][], v: Viewport, x: number, y: number, tol = 10): Note | null {
  let best: Note | null = null, bd = tol
  for (const [n, bx, by] of placed) { const [X, Y] = v.toScreen(bx, by), e = Math.hypot(X - x, Y - y); if (e <= bd) { bd = e; best = n } }
  return best
}
