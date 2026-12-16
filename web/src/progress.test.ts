import { describe, expect, it } from 'vitest'
import { Progress } from './progress'

const mem = () => { const m = new Map<string, string>(); return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), m } }
let clock = 1000
const tick = () => ++clock

describe('build progress', () => {
  it('keeps a tick for the next visit', () => {
    const kv = mem(); new Progress('a4000', kv, tick).set('C1', true)
    expect(new Progress('a4000', kv, tick).has('C1')).toBe(true)
  })
  it('keeps what two tabs ticked', () => {
    const kv = mem(), a = new Progress('a4000', kv, tick), b = new Progress('a4000', kv, tick)
    a.set('C1', true); b.set('C2', true)
    const c = new Progress('a4000', kv, tick); expect(c.has('C1') && c.has('C2')).toBe(true)
  })
  it('lets a later untick in another tab win', () => {
    const kv = mem(), a = new Progress('a4000', kv, tick), b = new Progress('a4000', kv, tick)
    a.set('C1', true); b.set('C1', false); a.set('C2', true)
    expect(new Progress('a4000', kv, tick).has('C1')).toBe(false)
  })
  it('ticks many and counts', () => {
    const p = new Progress('x', mem(), tick); p.setMany(['A', 'B', 'C'], true); p.set('B', false)
    expect(p.count(['A', 'B', 'C', 'D'])).toBe(2)
  })
  it('reset unticks everything, and an older export does not bring it back', () => {
    const kv = mem(), p = new Progress('x', kv, tick); p.setMany(['A', 'B'], true)
    const old = p.export(); p.reset()
    expect(p.count(['A', 'B'])).toBe(0)
    p.import(old); expect(p.count(['A', 'B'])).toBe(0)
  })
  it('restores from an export into an empty browser', () => {
    const p = new Progress('x', mem(), tick); p.setMany(['A', 'B'], true)
    const q = new Progress('x', mem(), tick); expect(q.import(p.export()).added).toBe(2); expect(q.has('A')).toBe(true)
  })
  it('refuses another board\'s file by name', () => {
    const p = new Progress('a500', mem(), tick); p.set('A', true)
    expect(() => new Progress('a4000', mem(), tick).import(p.export())).toThrow(/a500.*a4000/)
  })
  it('works without storage and says so', () => {
    const p = new Progress('x', null, tick); p.set('A', true); expect(p.has('A')).toBe(true); expect(p.saved).toBe(false)
    const bad = { getItem: () => null, setItem: () => { throw new Error('full') } }
    const q = new Progress('x', bad, tick); q.set('A', true); expect(q.saved).toBe(false); expect(q.has('A')).toBe(true)
  })
  it('reset also unticks what another tab ticked since this one loaded', () => {
    const kv = mem(), a = new Progress('x', kv, tick), b = new Progress('x', kv, tick)
    a.set('R5', true); b.reset()
    expect(new Progress('x', kv, tick).has('R5')).toBe(false)
  })
  it('refuses a file whose parts list is missing, with a plain message', () => {
    expect(() => new Progress('x', mem(), tick).import('{"format":1,"board":"x","at":null}')).toThrow('This is not a build progress file.')
  })
})
