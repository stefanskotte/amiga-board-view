import { describe, expect, it } from 'vitest'
import { silkRuns } from './silk'

describe('silkRuns', () => {
  it('groups neighbouring items of the same polarity and width, keeping the order', () => {
    const its = [[1, 15, 0, 0, 10, 0], [1, 15, 20, 0, 10, 0], [0, 0, 1, 1, 2, 1, 2, 2], [1, 15, 5, 5, 6, 6], [1, 0, 0, 0, 1, 0, 1, 1]]
    const r = silkRuns(its)
    expect(r.map(x => [x.pol, x.w, x.items.length])).toEqual([[1, 15, 2], [0, 0, 1], [1, 15, 1], [1, 0, 1]])
  })
  it('keeps a round flash: a stroke from a point to itself is a dot', () => {
    expect(silkRuns([[1, 100, 500, -500, 0, 0]])[0].items[0]).toEqual([500, -500, 500, -500])
  })
  it('reads each point after the first as a step from the last (tools/silk.py pack)', () => {
    expect(silkRuns([[1, 15, 1000, 2000, 10, 0, 0, -10]])[0].items[0]).toEqual([1000, 2000, 1010, 2000, 1010, 1990])
  })
  it('has nothing to draw for a board without a silkscreen', () => {
    expect(silkRuns(undefined)).toEqual([])
  })
})

describe('silkRuns merging', () => {
  it('draws all ink of one width between two knock-outs as one run, and keeps every knock-out in its place', () => {
    // ink w10, ink w20, ink w10, clear w0, ink w10: the two w10 inks before the clear merge; the ink after it stays after it
    const its = [[1, 10, 0, 0, 5, 0], [1, 20, 0, 0, 5, 0], [1, 10, 9, 9, 5, 0], [0, 0, 0, 0, 5, 0, 0, 5], [1, 10, 1, 1, 5, 0]]
    const r = silkRuns(its)
    expect(r.map(x => [x.pol, x.w, x.items.length])).toEqual([[1, 10, 2], [1, 20, 1], [0, 0, 1], [1, 10, 1]])
    expect(r[0].items[1]).toEqual([9, 9, 14, 9])
  })
})
