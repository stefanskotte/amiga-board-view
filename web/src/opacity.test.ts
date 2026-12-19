import { describe, expect, it } from 'vitest'
import { FULL, loadOpacity, saveOpacity, type Opacity } from './opacity'

const mem = () => { const m = new Map<string, string>(); return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v) }, m } }

describe('opacity of traces, parts and pins', () => {
  it('starts fully opaque', () => {
    expect(loadOpacity(mem())).toEqual(FULL)
    expect(loadOpacity(null)).toEqual(FULL)
  })
  it('is remembered', () => {
    const s = mem(), o: Opacity = { tracks: 0.3, parts: 0.5, pins: 1 }
    saveOpacity(s, o); expect(loadOpacity(s)).toEqual(o)
  })
  it('ignores what it cannot read and keeps values between 0 and 1', () => {
    const s = mem()
    s.setItem('abv-opacity', 'not json'); expect(loadOpacity(s)).toEqual(FULL)
    s.setItem('abv-opacity', JSON.stringify({ tracks: 2, parts: -1, pins: 'x' })); expect(loadOpacity(s)).toEqual({ tracks: 1, parts: 0, pins: 1 })
  })
  it('a store that throws (private mode) is no store', () => {
    const bad = { getItem: () => { throw new Error('no') }, setItem: () => { throw new Error('no') } }
    expect(loadOpacity(bad)).toEqual(FULL)
    expect(() => saveOpacity(bad, FULL)).not.toThrow()
  })
})
