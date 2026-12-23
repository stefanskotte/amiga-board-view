/* What a refresh brings back ("make sure if you accidentally refresh the browser, the state is kept for everything",
   Stefan, 23 December 2026). The address holds the board, part, signals, side, sheet and mode, and the project its notes and
   ticks; this is the rest of what was on screen. Kept in this tab only (sessionStorage) and used only when the address is
   still the one it was saved under, so a link someone opens always shows what the link says. */
const KEY = 'abv-resume'
export interface Camera { eye: number[]; at: number[]; turn: number; turnTo: number }
export interface Trail { part: string; pin?: string; k: number; ox: number; oy: number; side: 0 | 1 }
export interface Resume {
  hash: string; project?: string
  /** The 2D view: zoom and the board point in the middle. */
  view?: { k: number; x: number; y: number }; cam?: Camera
  /** Switches and sliders by element id. */
  on?: Record<string, boolean>; at?: Record<string, string>
  pane?: boolean; tab?: 'd' | 'n' | 'a'; info?: boolean
  signal?: string; star?: boolean; starPower?: boolean; allRows?: boolean; portBack?: boolean; trail?: Trail[]
  search?: string
  sheet?: { k: number; x: number; y: number; find: string }
  /** How far each list is scrolled, by element id. */
  scroll?: Record<string, number>
  preview?: string
}
type Store = Pick<Storage, 'getItem' | 'setItem'>

export function save(s: Store | null, r: Resume) { try { s?.setItem(KEY, JSON.stringify(r)) } catch { /* not kept */ } }

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v)
const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v)
const nums = (v: unknown, n: number): v is number[] => Array.isArray(v) && v.length === n && v.every(num)
const map = <T>(v: unknown, ok: (x: unknown) => x is T): Record<string, T> => isObj(v) ? Object.fromEntries(Object.entries(v).filter((e): e is [string, T] => ok(e[1]))) : {}
const bool = (v: unknown): v is boolean => typeof v === 'boolean', str = (v: unknown): v is string => typeof v === 'string'
const spot = (v: unknown) => isObj(v) && num(v.k) && v.k > 0 && num(v.x) && num(v.y) ? { k: v.k, x: v.x, y: v.y } : undefined

/** What was saved under this address, checked field by field; null when there is nothing or the address is another. */
export function load(s: Store | null, hash: string): Resume | null {
  let v: unknown; try { v = JSON.parse(s?.getItem(KEY) ?? 'null') } catch { return null }
  if (!isObj(v) || v.hash !== hash) return null
  const c = v.cam, sh = spot(v.sheet)
  return {
    hash, project: str(v.project) ? v.project : undefined, view: spot(v.view),
    cam: isObj(c) && nums(c.eye, 3) && nums(c.at, 3) && num(c.turn) && num(c.turnTo) ? { eye: c.eye, at: c.at, turn: c.turn, turnTo: c.turnTo } : undefined,
    on: map(v.on, bool), at: map(v.at, str), pane: bool(v.pane) ? v.pane : undefined, tab: v.tab === 'n' || v.tab === 'a' || v.tab === 'd' ? v.tab : undefined, info: v.info === true,
    signal: str(v.signal) ? v.signal : undefined, star: v.star !== false, starPower: v.starPower === true, allRows: v.allRows === true, portBack: v.portBack === true,
    trail: (Array.isArray(v.trail) ? v.trail : []).filter((t): t is Trail => isObj(t) && str(t.part) && (t.pin === undefined || str(t.pin)) && num(t.k) && t.k > 0 && num(t.ox) && num(t.oy) && (t.side === 0 || t.side === 1)),
    search: str(v.search) ? v.search : '', sheet: sh && { ...sh, find: isObj(v.sheet) && str(v.sheet.find) ? v.sheet.find : '' },
    scroll: map(v.scroll, num), preview: str(v.preview) ? v.preview : undefined,
  }
}
