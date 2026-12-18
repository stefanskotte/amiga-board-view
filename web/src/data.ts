import type { BoardData, BoardMeta, MeshData } from './types'
import type { Preview } from './preview'

async function get<T>(path: string): Promise<T> {
  const r = await fetch(path)
  if (!r.ok) throw new Error(`Could not load ${path} (HTTP ${r.status})`)
  return r.json() as Promise<T>
}

/** The list of boards. Offline: embedded. On the site: data/index.json next to the page. */
export function loadIndex(): Promise<BoardMeta[]> {
  return globalThis.ABV_DATA ? Promise.resolve(globalThis.ABV_DATA.index) : get('data/index.json')
}

/** One board's data, downloaded only when it is opened, with the meshes of its 3D models. */
export async function loadBoard(id: string): Promise<BoardData> {
  const e = globalThis.ABV_DATA
  if (e && !e.boards[id]) throw new Error(`Board ${id} is not in this file`)
  const d = e ? e.boards[id] : await get<BoardData>(`data/${encodeURIComponent(id)}.json`)
  if (d.models?.length && !d.meshes) {
    const all = await loadModels()   // without them the parts stay boxes: nothing else depends on them
    if (all) d.meshes = Object.fromEntries(d.models.filter(x => all[x[1]]).map(x => [x[1], all[x[1]]]))
  }
  return d
}
let models: Promise<Record<string, MeshData> | null> | null = null
function loadModels() {
  const e = globalThis.ABV_DATA
  return models ??= e ? Promise.resolve(e.models ?? null) : get<Record<string, MeshData>>('data/models.json').catch(() => null)
}

const previews = new Map<string, Promise<Preview>>()
/** A board's start-page drawing: embedded offline, else data/preview/<id>.json, fetched once (a failed fetch is tried again next time). */
export function loadPreview(id: string): Promise<Preview> {
  const e = globalThis.ABV_DATA
  if (e) return e.previews?.[id] ? Promise.resolve(e.previews[id]) : Promise.reject(new Error(`No preview of ${id} in this file`))
  let p = previews.get(id)
  if (!p) { p = get<Preview>(`data/preview/${encodeURIComponent(id)}.json`); p.catch(() => previews.delete(id)); previews.set(id, p) }
  return p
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
