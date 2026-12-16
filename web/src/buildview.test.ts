import { describe, expect, it } from 'vitest'
import { clusterArrows, edgePoint, minBox } from './buildview'

describe('build highlight geometry', () => {
  it('puts an arrow on the nearest edge, pointing at a part off screen', () => {
    const [x, y, a] = edgePoint(-200, 300, 800, 600)
    expect(x).toBe(18); expect(y).toBe(300); expect(a).toBeCloseTo(Math.PI)
    const [x2, y2, a2] = edgePoint(400, 900, 800, 600)
    expect([x2, y2]).toEqual([400, 582]); expect(a2).toBeCloseTo(Math.PI / 2)
  })
  it('grows a tiny part to at least 16 px around its centre', () => {
    expect(minBox(100, 100, 104, 102)).toEqual([94, 93, 110, 109])
    expect(minBox(0, 0, 40, 30)).toEqual([0, 0, 40, 30])
  })
  it('merges arrows that would overlap on the edge into one with a count', () => {
    const c = clusterArrows([[18, 18, 0], [30, 18, 0], [400, 18, 0], [41, 18, 0]], 24)
    expect(c.map(a => a[3])).toEqual([3, 1])
    expect(c[0][0]).toBeCloseTo(29.67, 1)
  })
})
