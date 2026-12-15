import { describe, expect, it } from 'vitest'
import { Viewport } from './view'

const v = () => { const x = new Viewport(); x.W = 800; x.H = 600; return x }

describe('viewport', () => {
  it('screen and board coordinates convert back and forth on both sides', () => {
    for (const side of [0, 1] as const) {
      const x = v(); x.fit([0, 0, 5000, 4000]); x.setSide(side)
      const [X, Y] = x.toScreen(1234, 2345)
      const [bx, by] = x.toBoard(X, Y)
      expect(bx).toBeCloseTo(1234); expect(by).toBeCloseTo(2345)
    }
  })
  it('fit centres the box', () => {
    const x = v(); x.fit([0, 0, 5000, 4000])
    const [X, Y] = x.toScreen(2500, 2000)
    expect(X).toBeCloseTo(400); expect(Y).toBeCloseTo(300)
  })
  it('flipping keeps the point at the centre of the screen', () => {
    const x = v(); x.fit([0, 0, 5000, 4000])
    const before = x.toBoard(400, 0)[0]
    x.setSide(1)
    expect(x.toBoard(400, 0)[0]).toBeCloseTo(before)
  })
  it('mirrors the bottom side', () => {
    const x = v(); x.fit([0, 0, 5000, 4000]); x.setSide(1)
    expect(x.toScreen(1000, 0)[0]).toBeGreaterThan(x.toScreen(4000, 0)[0])
  })
  it('zoom stays within its limits', () => {
    const x = v(); x.fit([0, 0, 5000, 4000])
    x.zoomAt(0, 0, 1e9); expect(x.k).toBe(1.5)
    x.zoomAt(0, 0, 1e-12); expect(x.k).toBe(0.005)
  })
})
