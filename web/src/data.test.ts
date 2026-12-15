import { afterEach, describe, expect, it, vi } from 'vitest'
import { STALE, latestOnly, loadBoard, loadIndex } from './data'
import type { BoardData } from './types'

const board = { format: 1, id: 'x', nets: [], tracks: [], vias: [], polys: [], parts: [], outline: [] } as BoardData

afterEach(() => { globalThis.ABV_DATA = undefined; vi.unstubAllGlobals() })

describe('loading data', () => {
  it('uses embedded data and never fetches (offline file)', async () => {
    vi.stubGlobal('fetch', () => { throw new Error('fetch must not be called offline') })
    globalThis.ABV_DATA = { index: [], boards: { x: board } }
    await expect(loadBoard('x')).resolves.toBe(board)
    await expect(loadIndex()).resolves.toEqual([])
  })
  it('fetches data/<id>.json relative to the page', async () => {
    const f = vi.fn(async () => new Response(JSON.stringify(board)))
    vi.stubGlobal('fetch', f)
    await loadBoard('x')
    expect(f).toHaveBeenCalledWith('data/x.json')
  })
  it('reports a failed download', async () => {
    vi.stubGlobal('fetch', async () => new Response('', { status: 404 }))
    await expect(loadBoard('x')).rejects.toThrow(/x/)
  })
})

describe('latestOnly', () => {
  it('lets only the newest load through when an older one finishes last', async () => {
    const latest = latestOnly<string>()
    let slow!: (v: string) => void
    const a = latest(new Promise<string>(r => { slow = r }))
    const b = latest(Promise.resolve('second'))
    slow('first')
    expect(await a).toBe(STALE)
    expect(await b).toBe('second')
  })
})
