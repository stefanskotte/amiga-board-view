import type { Model } from './model'
import { isColour, type Colour } from './colour'

/** Where a note sits: on a pin, on a part, or anywhere on the board (board units, 0.01 mm). */
export type Anchor = { kind: 'pin'; part: string; pin: string } | { kind: 'part'; part: string } | { kind: 'board'; x: number; y: number }
/** A bench note: the person's own record, never part of the board data.
 *  t: when it was last edited (for showing only). rev: how many times it was saved; the higher rev wins when copies meet. */
/** What a note says about its pin, part or spot at a glance (status keys 1, 2, 3; step 2 of the quick-notes design). */
export type Status = 'ok' | 'bad' | 'check'
/** colour: White, Red, Green or Yellow (20 December 2026); none keeps the theme's note colour. Optional everywhere: files
 *  without it read as before, and an older viewer drops it. */
export interface Note { id: string; at: Anchor; text: string; t: number; rev?: number; status?: Status; colour?: Colour }
/** A set of notes inside a project: the project's own list ("My notes", where new notes go) or a set that came from a
 *  file ("overlays" are no longer shown as such: 19 December 2026). It can be exported, sent, worked on and sent back.
 *  deleted: note id -> rev it had when deleted, so a deletion travels too. extra: notes from a newer version, kept as they are.
 *  from: where an imported set came from (a file name). hidden: not drawn on the board. */
export interface Overlay { id: string; title: string; created: number; notes: Note[]; deleted: Record<string, number>; extra: unknown[]; from?: string; hidden?: boolean }
export interface NoteFile {
  app: 'amiga-board-view'; kind: 'notes'; version: 1; board: string
  overlay: { id: string; title: string; created: number }; notes: Note[]; deleted?: Record<string, number>
}
export interface KV { getItem(k: string): string | null; setItem(k: string, v: string): void; removeItem?(k: string): void }
export interface ImportResult { overlay: string; added: number; updated: number; kept: number; removed?: number; conflicts?: number; skipped?: number }

export const MAX_TEXT = 4000, MAX_TITLE = 100, MAX_NAME = 32, MAX_NOTES = 5000, MAX_FILE = 2_000_000
const DAY = 86_400_000
export const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8)
const NOT_NOTES = 'This is not a notes file from Amiga Board View.'
const str = (v: unknown, max: number) => typeof v === 'string' && v.length > 0 && v.length <= max ? v : null
const hash = (t: string) => { let h = 5381; for (let i = 0; i < t.length; i++) h = (h * 33 + t.charCodeAt(i)) >>> 0; return h.toString(36) }

/** A note rebuilt from untrusted data with only the allowed fields, or null. Never repaired beyond trimming. */
function clean(n: unknown): Note | null {
  const o = n as Record<string, unknown>, a = o?.at as Record<string, unknown> | undefined
  const id = str(o?.id, 64); if (!id || typeof o.text !== 'string' || typeof o.t !== 'number' || !Number.isFinite(o.t) || !a) return null
  let at: Anchor
  if (a.kind === 'pin') { const part = str(a.part, MAX_NAME), pin = str(a.pin, MAX_NAME); if (!part || !pin) return null; at = { kind: 'pin', part, pin } }
  else if (a.kind === 'part') { const part = str(a.part, MAX_NAME); if (!part) return null; at = { kind: 'part', part } }
  else if (a.kind === 'board') { if (!Number.isFinite(a.x) || !Number.isFinite(a.y)) return null; at = { kind: 'board', x: Math.round(a.x as number), y: Math.round(a.y as number) } }
  else return null
  const rev = Number.isInteger(o.rev) && (o.rev as number) > 0 ? o.rev as number : 1
  const r: Note = { id, at, text: o.text.slice(0, MAX_TEXT), t: Math.min(o.t, Date.now() + DAY) > Date.now() + DAY ? Date.now() : Math.min(o.t, Date.now()), rev }
  if (o.status === 'ok' || o.status === 'bad' || o.status === 'check') r.status = o.status
  if (isColour(o.colour)) r.colour = o.colour
  return r
}
const same = (a: Anchor, b: Anchor) => a.kind === b.kind && (a.kind === 'board' ? a.x === (b as { x: number }).x && a.y === (b as { y: number }).y
  : a.part === (b as { part: string }).part && (a.kind === 'part' || a.pin === (b as { pin: string }).pin))
const tombs = (d: unknown) => { const r: Record<string, number> = {}; if (d && typeof d === 'object') for (const [k, v] of Object.entries(d)) if (k.length <= 64 && Number.isInteger(v)) r[k] = v as number; return r }
export function readOverlay(o: unknown): Overlay | null {
  const x = o as Record<string, unknown>, id = str(x?.id, 64); if (!id || !Array.isArray(x.notes)) return null
  const notes: Note[] = [], extra: unknown[] = Array.isArray(x.extra) ? x.extra : []
  for (const n of x.notes) { const c = clean(n); if (c) notes.push(c); else if (n && typeof n === 'object') extra.push(n) }
  const r: Overlay = { id, title: (str(x.title, 10_000) ?? 'Notes').slice(0, MAX_TITLE), created: Number(x.created) || 0, notes, deleted: tombs(x.deleted), extra }
  const from = str(x.from, 10_000); if (from) r.from = from.slice(0, MAX_TITLE)
  if (x.hidden === true) r.hidden = true
  return r
}

interface Count { added: number; updated: number; kept: number; removed: number; conflicts: number }
/** Merge notes and deletions into an overlay. The higher rev wins; at equal revs with different text both are kept. */
function merge(o: Overlay, notes: Note[], deleted: Record<string, number>, taken: Set<string>, c: Count) {
  for (let x of notes) {
    if (taken.has(x.id)) x = { ...x, id: newId() }   // the same id in another overlay: never overwrite a note there
    const tomb = o.deleted[x.id]
    if (tomb !== undefined && (x.rev ?? 1) <= tomb) continue
    const i = o.notes.findIndex(y => y.id === x.id)
    if (i < 0) {
      if (x.id.includes('~') && o.notes.some(y => y.text === x.text && same(y.at, x.at))) continue   // a copy we already have
      o.notes.push(x); c.added++; continue
    }
    const y = o.notes[i], xr = x.rev ?? 1, yr = y.rev ?? 1
    if (xr > yr) { o.notes[i] = x; c.updated++ }
    else if (xr < yr || (x.text === y.text && same(x.at, y.at))) c.kept++
    else {
      const id = x.id + '~' + xr + '~' + hash(x.text)
      if (!o.notes.some(z => z.id === id || (z.text === x.text && same(z.at, x.at)))) { o.notes.push({ ...x, id }); c.conflicts++ } else c.kept++
    }
  }
  for (const [id, r] of Object.entries(deleted)) {
    const i = o.notes.findIndex(y => y.id === id)
    if (i >= 0 && (o.notes[i].rev ?? 1) <= r) { o.notes.splice(i, 1); c.removed++ }
    o.deleted[id] = Math.max(o.deleted[id] ?? 0, r)
  }
}

/** The note overlays of one board, kept in the browser (localStorage). Without storage they live until the page closes.
 *  New notes go into the active overlay. Every write first merges what another tab may have stored. */
export class Notes {
  private sets: Overlay[] = []
  private gone: Record<string, true> = {}
  private act = ''
  saved: boolean
  warning = ''
  /** scope: the project these notes belong to; '' is the board's default project, stored as before projects. */
  constructor(readonly board: string, private kv: KV | null, readonly scope = '') {
    this.saved = !!kv
    const raw = this.read()
    if (raw === undefined) this.keepAside()
    else if (raw) { this.sets = raw.overlays; this.gone = raw.gone; this.act = raw.active }
    if (!this.sets.length) this.sets = [this.mine()]
    if (!this.sets.some(o => o.id === this.act)) this.act = this.sets[0].id
    // My notes is the list this browser made, where it has one; otherwise the list that was being written (an opened project)
    const me = this.me(false); if (me && this.sets.some(o => o.id === 'mine-' + me)) this.act = 'mine-' + me
  }
  private me(make: boolean): string {
    let me = ''
    try { me = this.kv?.getItem('abv-me') ?? ''; if (!me && make) { me = newId(); this.kv?.setItem('abv-me', me) } } catch { me = '' }
    return me
  }
  /** "My notes" has one id per browser, so tabs opened at the same time share it, while another person's never matches. */
  private mine(): Overlay {
    const me = this.me(true)
    return { id: 'mine-' + (me || newId()), title: 'My notes', created: Date.now(), notes: [], deleted: {}, extra: [] }
  }
  get key() { return notesKey(this.board, this.scope) }
  /** What is stored: null when nothing, undefined when it can't be read. */
  private read(): { overlays: Overlay[]; gone: Record<string, true>; active: string } | null | undefined {
    let t: string | null = null
    try { t = this.kv?.getItem(this.key) ?? null } catch { return null }
    if (!t) return null
    try {
      const d = JSON.parse(t) as Record<string, unknown>
      if (!d || !Array.isArray(d.overlays)) return undefined
      const gone: Record<string, true> = {}; if (d.gone && typeof d.gone === 'object') for (const k of Object.keys(d.gone)) gone[k] = true
      return { overlays: d.overlays.map(readOverlay).filter((o): o is Overlay => !!o), gone, active: String(d.active ?? '') }
    } catch { return undefined }
  }
  private keepAside() {
    try { const t = this.kv!.getItem(this.key)!; this.kv!.setItem(this.key + ':unreadable:' + Date.now(), t) } catch { /* nothing more we can do */ }
    this.warning = 'Notes saved earlier could not be read. They were kept aside unchanged; new notes start a fresh list.'
  }
  /** Take in what another tab stored. */
  reload() {
    const raw = this.read(); if (!raw) return
    Object.assign(this.gone, raw.gone)
    const c: Count = { added: 0, updated: 0, kept: 0, removed: 0, conflicts: 0 }
    for (const s of raw.overlays) {
      if (this.gone[s.id]) continue
      const o = this.sets.find(x => x.id === s.id)
      if (!o) { this.sets.push(s); continue }
      merge(o, s.notes, s.deleted, new Set(), c)
      for (const e of s.extra) if (!o.extra.some(x => JSON.stringify(x) === JSON.stringify(e))) o.extra.push(e)
    }
    this.sets = this.sets.filter(o => !this.gone[o.id])
    if (!this.sets.length) this.sets = [this.mine()]
    if (!this.sets.some(o => o.id === this.act)) this.act = this.sets[0].id
  }
  private persist() {
    if (!this.kv) return
    if (this.read() === undefined) this.keepAside(); else this.reload()
    try { this.kv.setItem(this.key, JSON.stringify({ active: this.act, overlays: this.sets, gone: this.gone })); this.saved = true } catch { this.saved = false }
  }
  overlays(): Overlay[] { return this.sets }
  /** My notes: the project's own list, where new notes go. */
  get active(): Overlay { return this.sets.find(o => o.id === this.act)! }
  /** The sets that came from files (or from before, when a project could have several). */
  sources(): Overlay[] { return this.sets.filter(o => o.id !== this.act) }
  setHidden(id: string, hidden: boolean) { const o = this.sets.find(x => x.id === id); if (o) { if (hidden) o.hidden = true; else delete o.hidden; this.persist() } }
  /** Remove a source with its notes. My notes is never removed. */
  removeOverlay(id: string) {
    if (id === this.act || !this.sets.some(o => o.id === id)) return
    this.gone[id] = true; this.sets = this.sets.filter(o => o.id !== id); this.persist()
  }
  /** Fold a source into My notes: its notes keep their ids, the source goes. */
  adopt(id: string) {
    const o = this.sets.find(x => x.id === id); if (!o || id === this.act) return
    const mine = this.active, have = new Set(mine.notes.map(n => n.id))
    for (const n of o.notes) mine.notes.push(have.has(n.id) ? { ...n, id: newId() } : n)
    o.notes = []; this.removeOverlay(id)
  }
  /** Notes of the active overlay. */
  all(): Note[] { return [...this.active.notes] }
  /** Every note of every overlay, with its overlay. */
  everything(): [Note, Overlay][] { return this.sets.flatMap(o => o.notes.map((n): [Note, Overlay] => [n, o])) }
  find(a: Anchor): Note | undefined { return this.active.notes.find(n => same(n.at, a)) }
  /** Save into the overlay that holds the note already, else into the active one. Each save raises the note's rev. */
  save(n: Note, into?: string) {
    const o = this.sets.find(x => x.notes.some(y => y.id === n.id)) ?? this.sets.find(x => x.id === into) ?? this.active
    const i = o.notes.findIndex(x => x.id === n.id), rev = (i >= 0 ? o.notes[i].rev ?? 1 : o.deleted[n.id] ?? 0) + 1
    const v: Note = { id: n.id, at: n.at, text: n.text.slice(0, MAX_TEXT), t: n.t, rev }
    if (n.status) v.status = n.status
    if (isColour(n.colour)) v.colour = n.colour
    if (i >= 0) o.notes[i] = v; else o.notes.push(v)
    this.persist()
  }
  /** Delete a note. Returns it as it was and the set it was in, for Undo. */
  remove(id: string): [Note, string] | null {
    let r: [Note, string] | null = null
    for (const o of this.sets) { const n = o.notes.find(x => x.id === id); if (n) { o.deleted[id] = n.rev ?? 1; o.notes = o.notes.filter(x => x.id !== id); r = [n, o.id] } }
    this.persist(); return r
  }
  /** Undo a delete: the same note back in its own set, at a rev above the deletion so it wins wherever they meet. */
  restore(n: Note, into: string) { this.save(n, into) }
  /** Attach a note somewhere else; text and date stay. Returns where it was, or null when there is no such note. */
  move(id: string, at: Anchor): Anchor | null {
    const n = this.sets.flatMap(o => o.notes).find(x => x.id === id); if (!n) return null
    this.save({ ...n, at }); return n.at
  }
  /** title: the name the file gives the set (My notes goes out under the project's name). */
  exportFile(id: string, title?: string): string {
    const o = this.sets.find(x => x.id === id) ?? this.active
    const f: NoteFile = { app: 'amiga-board-view', kind: 'notes', version: 1, board: this.board, overlay: { id: o.id, title: (title ?? o.title).slice(0, MAX_TITLE), created: o.created }, notes: o.notes, deleted: o.deleted }
    return JSON.stringify(f, null, 1)
  }
  /** Bring in an exported overlay. A new one is added under its own title; the same overlay coming back is merged
   *  (higher rev wins, both kept when both changed, deletions applied). Malformed notes are skipped, never repaired. */
  import(text: string, from?: string): ImportResult {
    if (text.length > MAX_FILE) throw new Error('This file is too large to be a notes file.')
    let f: NoteFile
    try { f = JSON.parse(text) } catch { throw new Error(NOT_NOTES) }
    const oid = str(f?.overlay?.id, 64)
    if (!f || f.app !== 'amiga-board-view' || f.kind !== 'notes' || !Array.isArray(f.notes) || !oid) throw new Error(NOT_NOTES)
    if (f.board !== this.board) throw new Error(`These notes are for board ${String(f.board).slice(0, MAX_NAME)}. Open that board to import them.`)
    let o = this.sets.find(x => x.id === oid)
    if (!o) {
      o = { id: oid, title: (str(f.overlay.title, 1_000_000) ?? 'Imported notes').slice(0, MAX_TITLE), created: Math.min(Number(f.overlay.created) || Date.now(), Date.now()), notes: [], deleted: {}, extra: [] }
      this.sets.push(o); delete this.gone[oid]
    }
    if (from && o.id !== this.act) o.from = from.slice(0, MAX_TITLE)
    const taken = new Set(this.sets.filter(x => x !== o).flatMap(x => x.notes.map(n => n.id)))
    const good: Note[] = []; let skipped = Math.max(0, f.notes.length - MAX_NOTES)
    for (const n of f.notes.slice(0, MAX_NOTES)) { const c = clean(n); if (c) good.push(c); else skipped++ }
    const c: Count = { added: 0, updated: 0, kept: 0, removed: 0, conflicts: 0 }
    merge(o, good, tombs(f.deleted), taken, c)
    this.persist()
    const r: ImportResult = { overlay: o.title, added: c.added, updated: c.updated, kept: c.kept }
    if (c.removed) r.removed = c.removed
    if (c.conflicts) r.conflicts = c.conflicts
    if (skipped) r.skipped = skipped
    return r
  }
}

/** Where a project's notes are stored. The default project ('') keeps the key used before projects. */
export const notesKey = (board: string, scope: string) => 'abv-notes:' + board + (scope ? '@' + scope : '')

/** Where a note is drawn, in board units: a pin at its pad, a part at its top-right corner. Null when the pin or part is not on this board. */
export function where(n: Note, m: Model): [number, number] | null {
  const a = n.at
  if (a.kind === 'board') return [a.x, a.y]
  const p = m.parts.find(o => o.ref === a.part); if (!p) return null
  if (a.kind === 'part') return [p.bb[2], p.bb[1]]
  const d = p.pads.find(q => q.n === a.pin); return d ? [d.x, d.y] : null
}

/** word: what a pad is called on the board, 'pad' where pads are numbered in file order (Model.pin). */
export const label = (n: Note, word: 'pin' | 'pad' = 'pin') => n.at.kind === 'pin' ? n.at.part + ' ' + word + ' ' + n.at.pin : n.at.kind === 'part' ? n.at.part : 'On the board'
