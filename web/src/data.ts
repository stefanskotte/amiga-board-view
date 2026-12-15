import type { BoardData, BoardMeta } from './types'

async function get<T>(path: string): Promise<T> {
  const r = await fetch(path)
  if (!r.ok) throw new Error(`Could not load ${path} (HTTP ${r.status})`)
  return r.json() as Promise<T>
}

/** The list of boards. Offline: embedded. On the site: data/index.json next to the page. */
export function loadIndex(): Promise<BoardMeta[]> {
  return globalThis.ABV_DATA ? Promise.resolve(globalThis.ABV_DATA.index) : get('data/index.json')
}

/** One board's data, downloaded only when it is opened. */
export function loadBoard(id: string): Promise<BoardData> {
  const e = globalThis.ABV_DATA
  if (e) return e.boards[id] ? Promise.resolve(e.boards[id]) : Promise.reject(new Error(`Board ${id} is not in this file`))
  return get(`data/${encodeURIComponent(id)}.json`)
}

export const STALE = Symbol('stale')

/** Wrap loads so a slow, older load can never overwrite a newer choice. */
export function latestOnly<T>() {
  let n = 0
  return async (p: Promise<T>): Promise<T | typeof STALE> => {
    const mine = ++n
    let v: T
    try { v = await p } catch (e) { if (mine !== n) return STALE; throw e }   // an older failure must not overwrite a newer choice
    return mine === n ? v : STALE
  }
}
