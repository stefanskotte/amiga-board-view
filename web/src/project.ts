/* Projects: one per physical board ("a project per physical board, several at once", Stefan, 17 December 2026).
   A project is a name and a board design, with its own notes and overlays, build ticks, followed signals and last view.
   The list lives in localStorage (abv-projects); each project's notes and ticks under its own keys (notes.ts,
   progress.ts). Saved as one .abv file ("a single file with abv file extension that contains a saved state", Stefan,
   19 December 2026). A file is only ever read as data, checked field by field; nothing from it is run or shown as HTML. */
import { MAX_NAME, MAX_NOTES, newId, notesKey, readOverlay, type KV, type Overlay } from './notes'
import { readPcb, type PcbColours } from './pcb'
import { buildKey, type Ticks } from './progress'

export const FORMAT = 'amiga-board-view-project', VERSION = 2   // 2 (19 December 2026): notes may have a status; 1 is still read
export const MAX_PROJECT_FILE = 5_000_000, MAX_OVERLAYS = 50, MAX_TICKS = 20_000, MAX_SIGNALS = 8, MAX_PNAME = 80, MAX_SIGNAL = 200
const LIST = 'abv-projects'
const NOT_PROJECT = 'This is not an Amiga Board View project file (.abv).'
const KNOWN = new Set(['format', 'version', 'app', 'saved', 'name', 'board', 'notes', 'build', 'followed', 'view', 'pcb'])
const UNSAFE = new Set(['__proto__', 'constructor', 'prototype'])

/** Where the project was left: 2D or 3D, the side, the zoom (k) and the board point at the middle of the view, the mode. */
export interface ProjectView { dim: '2d' | '3d'; side: 0 | 1; k: number; x: number; y: number; mode: 'repair' | 'build' }
/** The followed signals by name (oldest first), and following through series parts. */
export interface Followed { signals: string[]; through: { on: boolean; depth: number } }
/** One project in the list. scope: what its notes and ticks are stored under ('' for a board's default project,
 *  which keeps the keys used before projects). extra: top-level keys of an opened file this version does not know. */
export interface ProjectMeta { id: string; name: string; board: string; scope: string; created: number; followed?: Followed; view?: ProjectView; pcb?: PcbColours; extra?: Record<string, unknown> }
/** Everything a project file holds. */
export interface ProjectData {
  name: string; board: string
  notes: { active: string; overlays: Overlay[] }
  build: Ticks
  followed?: Followed; view?: ProjectView
  /** The board's colours, when they are not the theme's. */
  pcb?: PcbColours
  extra: Record<string, unknown>
}

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v)
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v)
/** A name as one line of plain text, at most MAX_PNAME characters. */
export const cleanName = (v: unknown) => typeof v === 'string' ? v.replace(/\s+/g, ' ').trim().slice(0, MAX_PNAME).trim() : ''

export function readFollowed(v: unknown): Followed | undefined {
  if (!isObj(v)) return undefined
  const signals = (Array.isArray(v.signals) ? v.signals : []).filter((s): s is string => typeof s === 'string' && s.length > 0 && s.length <= MAX_SIGNAL).slice(0, MAX_SIGNALS)
  const t = isObj(v.through) ? v.through : {}
  return { signals, through: { on: t.on === true, depth: [1, 2, 3].includes(t.depth as number) ? t.depth as number : 1 } }
}
export function readView(v: unknown): ProjectView | undefined {
  if (!isObj(v)) return undefined
  if ((v.dim !== '2d' && v.dim !== '3d') || (v.side !== 0 && v.side !== 1) || !fin(v.k) || v.k <= 0 || v.k > 1000 || !fin(v.x) || !fin(v.y)
    || Math.abs(v.x) > 1e7 || Math.abs(v.y) > 1e7 || (v.mode !== 'repair' && v.mode !== 'build')) return undefined
  return { dim: v.dim, side: v.side, k: v.k, x: v.x, y: v.y, mode: v.mode }
}
function readTicks(v: unknown): Ticks {
  const r: Ticks = {}; if (!isObj(v)) return r
  let n = 0
  for (const [ref, t] of Object.entries(v)) {
    if (n >= MAX_TICKS) break
    if (!ref || ref.length > MAX_NAME || UNSAFE.has(ref) || !Array.isArray(t) || (t[0] !== 0 && t[0] !== 1) || !fin(t[1])) continue
    r[ref] = [t[0], t[1]]; n++
  }
  return r
}
function readNotes(v: unknown): ProjectData['notes'] {
  if (!isObj(v) || !Array.isArray(v.overlays)) return { active: '', overlays: [] }
  const overlays = v.overlays.slice(0, MAX_OVERLAYS).map(readOverlay).filter((o): o is Overlay => !!o)
  for (const o of overlays) { o.notes = o.notes.slice(0, MAX_NOTES); o.extra = o.extra.slice(0, MAX_NOTES) }
  const active = typeof v.active === 'string' && overlays.some(o => o.id === v.active) ? v.active : overlays[0]?.id ?? ''
  return { active, overlays }
}

/** The project as the text of an .abv file. Unknown keys from an opened file go back in, never over known ones. */
export function writeProject(d: ProjectData, now = Date.now()): string {
  const f: Record<string, unknown> = {}
  for (const [k, v] of Object.entries(d.extra)) if (!KNOWN.has(k) && !UNSAFE.has(k)) f[k] = v
  Object.assign(f, {
    format: FORMAT, version: VERSION, app: 'Amiga Board View', saved: new Date(now).toISOString(), name: d.name, board: d.board,
    notes: d.notes, build: d.build, ...d.followed ? { followed: d.followed } : {}, ...d.view ? { view: d.view } : {}, ...d.pcb ? { pcb: d.pcb } : {},
  })
  // the known keys first, for anyone who opens the file in an editor
  const order = ['format', 'version', 'app', 'saved', 'name', 'board', 'followed', 'view', 'pcb', 'build', 'notes']
  const out: Record<string, unknown> = {}
  for (const k of order) if (k in f) out[k] = f[k]
  for (const k of Object.keys(f)) if (!(k in out)) out[k] = f[k]
  return JSON.stringify(out, null, 1)
}

/** Read an .abv file. boards: the board ids this viewer has. Throws an Error whose message says what is wrong. */
export function readProject(text: string, boards: string[]): ProjectData {
  if (text.length > MAX_PROJECT_FILE) throw new Error('This file is too large to be a project file (over 5 MB).')
  let f: unknown
  try { f = JSON.parse(text) } catch { throw new Error(NOT_PROJECT) }
  if (!isObj(f) || f.format !== FORMAT) throw new Error(NOT_PROJECT)
  if (!Number.isInteger(f.version) || (f.version as number) < 1) throw new Error(NOT_PROJECT)
  if ((f.version as number) > VERSION) throw new Error('This project was saved by a newer version of Amiga Board View. Use the latest viewer to open it.')
  const board = typeof f.board === 'string' ? f.board : ''
  if (!boards.includes(board)) throw new Error(`This project is for board ${board.slice(0, MAX_NAME) || '(none given)'}, which is not one this viewer has.`)
  const extra: Record<string, unknown> = {}
  for (const [k, v] of Object.entries(f)) if (!KNOWN.has(k) && !UNSAFE.has(k)) extra[k] = v
  return { name: cleanName(f.name) || 'Opened project', board, notes: readNotes(f.notes), build: readTicks(f.build), followed: readFollowed(f.followed), view: readView(f.view), pcb: readPcb(f.pcb), extra }
}

/** name, or name (2), (3)... when it is taken (case does not matter). */
export function uniqueName(name: string, taken: string[]): string {
  const t = new Set(taken.map(x => x.toLowerCase()))
  if (!t.has(name.toLowerCase())) return name
  for (let i = 2; ; i++) { const n = `${name} (${i})`; if (!t.has(n.toLowerCase())) return n }
}
/** The file name for a project: its name in letters, digits and dashes, then .abv ("Peter's A1200" -> Peters-A1200.abv). */
export function fileName(name: string): string {
  const s = name.replace(/['’]/g, '').replace(/[^A-Za-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60).replace(/-+$/, '')
  return (s || 'project') + '.abv'
}

interface Stored { version: 1; projects: ProjectMeta[]; last: Record<string, string>; current: string }
function readMeta(v: unknown): ProjectMeta | null {
  if (!isObj(v) || typeof v.id !== 'string' || !v.id || v.id.length > 64 || typeof v.board !== 'string' || !v.board) return null
  const extra: Record<string, unknown> = {}
  if (isObj(v.extra)) for (const [k, x] of Object.entries(v.extra)) if (!KNOWN.has(k) && !UNSAFE.has(k)) extra[k] = x
  return { id: v.id, name: cleanName(v.name) || v.board, board: v.board, scope: typeof v.scope === 'string' ? v.scope : v.id, created: fin(v.created) ? v.created : 0,
    followed: readFollowed(v.followed), view: readView(v.view), pcb: readPcb(v.pcb), extra }
}

/** The projects in this browser. Every change reads the stored list first, so another tab's changes are kept. */
export class Projects {
  constructor(private kv: KV) {}
  private read(): Stored {
    const empty: Stored = { version: 1, projects: [], last: {}, current: '' }
    let t: string | null = null
    try { t = this.kv.getItem(LIST) } catch { return empty }
    if (!t) return empty
    try {
      const d = JSON.parse(t)
      if (!isObj(d) || !Array.isArray(d.projects)) throw new Error('bad')
      const last: Record<string, string> = {}
      if (isObj(d.last)) for (const [b, id] of Object.entries(d.last)) if (typeof id === 'string' && !UNSAFE.has(b)) last[b] = id
      return { version: 1, projects: d.projects.map(readMeta).filter((p): p is ProjectMeta => !!p), last, current: typeof d.current === 'string' ? d.current : '' }
    } catch {
      try { this.kv.setItem(LIST + ':unreadable:' + Date.now(), t); this.kv.setItem(LIST, '') } catch { /* nothing more we can do */ }
      return empty
    }
  }
  private write(s: Stored) { try { this.kv.setItem(LIST, JSON.stringify(s)) } catch { /* not kept */ } }
  private change<T>(f: (s: Stored) => T): T { const s = this.read(), r = f(s); this.write(s); return r }

  list(): ProjectMeta[] { return this.read().projects }
  get(id: string): ProjectMeta | undefined { return this.list().find(p => p.id === id) }
  /** The project last used, of any board. */
  get current(): string { return this.read().current }
  setCurrent(id: string) { this.change(s => { const p = s.projects.find(x => x.id === id); if (p) { s.current = id; s.last[p.board] = id } }) }

  /** Notes or ticks stored before projects become each board's default project, under the same keys. */
  migrate(boards: { id: string; name: string }[]) {
    this.change(s => {
      for (const b of boards) {
        if (s.projects.some(p => p.board === b.id && p.scope === '')) continue
        let has = false
        try { has = !!this.kv.getItem(notesKey(b.id, '')) || !!this.kv.getItem(buildKey(b.id, '')) } catch { /* none */ }
        if (has) s.projects.push(this.defaultOf(b.id, b.name, s))
      }
    })
  }
  private defaultOf(board: string, name: string, s: Stored): ProjectMeta {
    return { id: 'default-' + board, name: uniqueName(cleanName(name) || board, s.projects.map(p => p.name)), board, scope: '', created: Date.now(), extra: {} }
  }
  /** The project a board opens in: the one last used on it, else its default project (made now if need be). */
  forBoard(board: string, name: string): ProjectMeta {
    return this.change(s => {
      const last = s.projects.find(p => p.id === s.last[board] && p.board === board)
      if (last) return last
      let d = s.projects.find(p => p.board === board && p.scope === '')
      if (!d) { d = this.defaultOf(board, name, s); s.projects.push(d) }
      return d
    })
  }
  create(name: string, board: string): ProjectMeta {
    return this.change(s => {
      const id = 'p' + newId(), p: ProjectMeta = { id, name: uniqueName(cleanName(name) || 'New project', s.projects.map(x => x.name)), board, scope: id, created: Date.now(), extra: {} }
      s.projects.push(p); return p
    })
  }
  /** Returns the name given, made unique; the old name when the new one is empty. */
  rename(id: string, name: string): string {
    return this.change(s => {
      const p = s.projects.find(x => x.id === id); if (!p) return ''
      const n = cleanName(name); if (n) p.name = uniqueName(n, s.projects.filter(x => x !== p).map(x => x.name))
      return p.name
    })
  }
  /** Delete a project with its notes and ticks. */
  remove(id: string) {
    this.change(s => {
      const p = s.projects.find(x => x.id === id); if (!p) return
      for (const k of [notesKey(p.board, p.scope), buildKey(p.board, p.scope)]) try { if (this.kv.removeItem) this.kv.removeItem(k); else this.kv.setItem(k, '') } catch { /* gone with the list entry */ }
      s.projects = s.projects.filter(x => x !== p)
      if (s.last[p.board] === id) delete s.last[p.board]
      if (s.current === id) s.current = ''
    })
  }
  /** Keep where the project was left. */
  update(id: string, u: { followed?: Followed; view?: ProjectView }) {
    this.change(s => { const p = s.projects.find(x => x.id === id); if (p) { if (u.followed) p.followed = u.followed; if (u.view) p.view = u.view } })
  }
  /** The project's board colours; none for the theme's. */
  setPcb(id: string, c: PcbColours | undefined) { this.change(s => { const p = s.projects.find(x => x.id === id); if (p) p.pcb = c }) }
  /** An opened file as a new project: a new id and a name not in use. Never merged into an existing project. */
  add(d: ProjectData): ProjectMeta {
    const p = this.change(s => {
      const id = 'p' + newId(), p: ProjectMeta = { id, name: uniqueName(d.name, s.projects.map(x => x.name)), board: d.board, scope: id, created: Date.now(), followed: d.followed, view: d.view, pcb: d.pcb, extra: d.extra }
      s.projects.push(p); return p
    })
    try {
      if (d.notes.overlays.length) this.kv.setItem(notesKey(p.board, p.scope), JSON.stringify({ active: d.notes.active, overlays: d.notes.overlays, gone: {} }))
      if (Object.keys(d.build).length) this.kv.setItem(buildKey(p.board, p.scope), JSON.stringify({ format: 1, board: p.board, at: d.build }))
    } catch { this.remove(p.id); throw new Error('This browser has no room to keep the project. Delete a project you no longer need and try again.') }
    return p
  }
  /** Everything the project holds, to save to a file. */
  dataOf(id: string): ProjectData | undefined {
    const p = this.get(id); if (!p) return undefined
    const parse = (k: string) => { try { const t = this.kv.getItem(k); return t ? JSON.parse(t) : null } catch { return null } }
    const st = parse(buildKey(p.board, p.scope))
    return { name: p.name, board: p.board, notes: readNotes(parse(notesKey(p.board, p.scope))), build: readTicks(isObj(st) ? st.at : null), followed: p.followed, view: p.view, pcb: p.pcb, extra: p.extra ?? {} }
  }
}
