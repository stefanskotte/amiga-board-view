import { describe, expect, it } from 'vitest'
import { Motion, plan, SETTLE, type Held } from './layercache'

const runs = [{}], other = [{}]
const want = (xf: [number, number, number, number], o: Partial<{ key: unknown[]; w: number; h: number }> = {}) => ({ key: o.key ?? [runs, '#fff'], xf, w: o.w ?? 1000, h: o.h ?? 600 })
const held = (xf: [number, number, number, number], mx = 0, my = 0, o: Partial<Held> = {}): Held => ({ key: [runs, '#fff'], xf, mx, my, w: 1000, h: 600, ...o })

describe('plan: at rest', () => {
  it('draws when nothing is held yet, with no margin (as drawn before the cache)', () => {
    expect(plan(null, want([2, 2, 10, 20]), false)).toEqual({ do: 'draw', mx: 0, my: 0 })
  })
  it('reuses the layer when nothing about it changed (a hover or a selection redraw)', () => {
    expect(plan(held([2, 2, 10, 20]), want([2, 2, 10, 20]), false)).toEqual({ do: 'reuse' })
  })
  it('redraws crisply when the motion stopped: a layer drawn while moving, or with a margin, is never kept at rest', () => {
    expect(plan(held([2, 2, 10, 20]), want([3, 3, 10, 20]), false)).toEqual({ do: 'draw', mx: 0, my: 0 })
    expect(plan(held([2, 2, 10, 20], 250, 150), want([2, 2, 10, 20]), false)).toEqual({ do: 'draw', mx: 0, my: 0 })
  })
  it('redraws when the board, side, colour (theme) or canvas size changed', () => {
    const h = held([2, 2, 10, 20])
    expect(plan(h, want([2, 2, 10, 20], { key: [other, '#fff'] }), false).do).toBe('draw')   // another board or side
    expect(plan(h, want([2, 2, 10, 20], { key: [runs, '#000'] }), false).do).toBe('draw')   // theme
    expect(plan(h, want([2, 2, 10, 20], { w: 1200 }), false).do).toBe('draw')   // resize or devicePixelRatio
    expect(plan(h, want([2, 2, 10, 20], { h: 700 }), false).do).toBe('draw')
  })
})

describe('plan: while moving', () => {
  it('lays the held layer moved and scaled when it still covers the canvas', () => {
    // held with a 250 x 150 margin; panned 40 px right and 30 px down
    expect(plan(held([2, 2, 10, 20], 250, 150), want([2, 2, 50, 50]), true)).toEqual({ do: 'blit', s: 1, x: -210, y: -120 })
    // zoomed in 2x about the canvas middle from a layer with no margin: still covers
    const p = plan(held([1, 1, 0, 0]), want([2, 2, -500, -300]), true)
    expect(p).toEqual({ do: 'blit', s: 2, x: -500, y: -300 })
  })
  it('a pan lays the layer on whole pixels, so it is not blurred', () => {
    expect(plan(held([2, 2, 10, 20], 250, 150), want([2, 2, 50.3, 49.6]), true)).toEqual({ do: 'blit', s: 1, x: -210, y: -120 })
  })
  it('the bottom side, drawn mirrored, scales the same way', () => {
    expect(plan(held([-2, 2, 900, 20], 250, 150), want([-2, 2, 910, 20]), true)).toEqual({ do: 'blit', s: 1, x: -240, y: -150 })
  })
  it('redraws with a margin when the view leaves the held area', () => {
    expect(plan(held([2, 2, 10, 20]), want([2, 2, 13, 20]), true)).toEqual({ do: 'draw', mx: 250, my: 150 })   // a pan with no margin
    expect(plan(held([2, 2, 10, 20], 250, 150), want([2, 2, 300, 20]), true).do).toBe('draw')   // panned past the margin
    expect(plan(held([2, 2, 0, 0], 250, 150), want([1, 1, 0, 0]), true).do).toBe('draw')   // zoomed out past it
  })
  it('redraws rather than stretch a layer more than twice, or turn it over', () => {
    expect(plan(held([1, 1, 0, 0]), want([2.5, 2.5, -750, -450]), true).do).toBe('draw')
    expect(plan(held([2, 2, 10, 20], 250, 150), want([-2, 2, 10, 20]), true).do).toBe('draw')
  })
  it('redraws when the board, colour or size changed, even while moving', () => {
    expect(plan(held([2, 2, 10, 20], 250, 150), want([2, 2, 10, 20], { key: [runs, '#000'] }), true).do).toBe('draw')
    expect(plan(held([2, 2, 10, 20], 250, 150), want([2, 2, 10, 20], { w: 0 }), true)).toEqual({ do: 'none' })
  })
  it('has nothing to draw on a canvas of no size (not laid out yet)', () => {
    expect(plan(null, want([2, 2, 0, 0], { w: 0 }), false)).toEqual({ do: 'none' })
    expect(plan(null, want([2, 2, 0, 0], { h: 0 }), true)).toEqual({ do: 'none' })
  })
})

describe('Motion', () => {
  it('is at rest until the view changes, moving until it has been still for SETTLE ms', () => {
    const m = new Motion()
    expect(m.update([1, 1, 0, 0], 0)).toBe(false)   // the first frame: nothing to compare with
    expect(m.update([1, 1, 0, 0], 500)).toBe(false)
    expect(m.update([1, 1, 5, 0], 510)).toBe(true)   // a pan
    expect(m.update([1, 1, 5, 0], 510 + SETTLE - 1)).toBe(true)   // a hover redraw just after it
    expect(m.wait(510 + SETTLE - 1)).toBe(1)
    expect(m.update([1, 1, 5, 0], 510 + SETTLE)).toBe(false)
    expect(m.wait(510 + SETTLE)).toBe(0)
  })
})
