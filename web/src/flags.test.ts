import { describe, expect, it } from 'vitest'
import { FLAG_H, flagAt, layout, MERGE } from './flags'

const measure = (s: string) => s.length * 7
const f = (id: string, x: number, y: number, label = id) => ({ id, x, y, label, mine: true })

describe('flags', () => {
  it('stand on a stem above their point, the same size at every zoom', () => {
    const [a] = layout([f('a', 100, 200, '6')], { stem: 14, measure })
    expect(a.ids).toEqual(['a']); expect([a.x, a.y]).toEqual([100, 200])
    expect(a.b).toBe(200 - 14); expect(a.b - a.t).toBe(FLAG_H); expect(a.l).toBeLessThanOrEqual(100)
    expect(a.r - a.l).toBeGreaterThanOrEqual(measure('6') + 20)
  })
  it('flags closer than the merge distance become one count flag; farther ones stay apart', () => {
    const L = layout([f('a', 100, 200), f('b', 100 + MERGE - 1, 200), f('c', 100 + 3 * MERGE, 200)], { stem: 14, measure })
    expect(L.map(x => [x.ids, x.count])).toEqual([[['a', 'b'], 2], [['c'], 1]])
  })
  it('an open cluster fans out into a column, one flag per note', () => {
    const L = layout([f('a', 100, 200), f('b', 110, 205)], { stem: 14, measure, open: 'a b' })
    expect(L.map(x => x.ids)).toEqual([['a'], ['b']])
    expect(L[1].b).toBeLessThan(L[0].t)
  })
  it('the flag under a point wins, the topmost first; a miss is null', () => {
    const L = layout([f('a', 100, 200), f('c', 300, 200)], { stem: 14, measure })
    expect(flagAt(L, L[0].l + 3, L[0].t + 5)?.ids).toEqual(['a'])
    expect(flagAt(L, 100, L[0].b + 3)?.ids).toEqual(['a'])   // on its stem
    expect(flagAt(L, 100, 200, 8)).toBeNull()   // the point it is attached to stays free: a click there follows the pin
    expect(flagAt(L, 200, 100)).toBeNull()
    expect(flagAt(L, L[1].r + 6, L[1].t, 8)?.ids).toEqual(['c'])   // a finger gets more room
  })
  it('flags off screen are left out', () => {
    expect(layout([f('a', -500, 200), f('b', 100, 5000)], { stem: 14, measure, W: 800, H: 600 })).toEqual([])
  })
  it('a flag carries its note colour; a count flag only when all its notes share one', () => {
    const c = (id: string, x: number, colour?: string) => ({ ...f(id, x, 200), colour })
    const [a] = layout([c('a', 100, 'red')], { stem: 14, measure })
    expect(a.colour).toBe('red')
    expect(layout([c('a', 100, 'red'), c('b', 105, 'red')], { stem: 14, measure })[0].colour).toBe('red')
    expect(layout([c('a', 100, 'red'), c('b', 105, 'green')], { stem: 14, measure })[0].colour).toBeUndefined()
    expect(layout([c('a', 100, 'red'), c('b', 105, 'green')], { stem: 14, measure, open: 'a b' }).map(x => x.colour)).toEqual(['red', 'green'])
  })
})
