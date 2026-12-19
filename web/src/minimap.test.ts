import { describe, expect, it } from 'vitest'
import { centreOn, fromMini, miniFit, miniRect, minimapDefault, seenBox, seenShare, toMini, wantMinimap } from './minimap'
import { Viewport } from './view'
import type { Box } from './model'

const BOX: Box = [0, 0, 20000, 10000]   // a board 200 x 100 mm
const v = (side: 0 | 1 = 0) => { const x = new Viewport(); x.W = 800; x.H = 600; x.side = side; x.fit(BOX); return x }

describe('minimap fit', () => {
  it('fits the board inside the minimap, keeping its shape, centred', () => {
    const f = miniFit(BOX, 300, 140, 0, 4)
    expect(f.s).toBeCloseTo(132 / 10000)   // the height limits it
    const [x0, y0] = toMini(f, 0, 0), [x1, y1] = toMini(f, 20000, 10000)
    expect(y0).toBeCloseTo(4); expect(y1).toBeCloseTo(136)
    expect((x0 + x1) / 2).toBeCloseTo(150)
  })
  it('mirrors the bottom side the way the board view does', () => {
    const f = miniFit(BOX, 300, 140, 1, 4)
    expect(toMini(f, 1000, 0)[0]).toBeGreaterThan(toMini(f, 19000, 0)[0])
  })
  it('converts minimap and board coordinates back and forth on both sides', () => {
    for (const side of [0, 1] as const) {
      const f = miniFit(BOX, 300, 140, side)
      const [X, Y] = toMini(f, 1234, 5678), [x, y] = fromMini(f, X, Y)
      expect(x).toBeCloseTo(1234); expect(y).toBeCloseTo(5678)
    }
  })
})

describe('the view rectangle', () => {
  it('is the whole board, and more, when the board is fitted', () => {
    const b = seenBox(v(), 800, 600)
    expect(b[0]).toBeLessThanOrEqual(0); expect(b[2]).toBeGreaterThanOrEqual(20000)
    expect(seenShare(b, BOX)).toBeCloseTo(1)
  })
  it('is the part of the board on screen when zoomed in', () => {
    const x = v(); x.k = 0.04; x.ox = -100 * 0.04; x.oy = -200 * 0.04   // board point (100, 200) at the top left
    const b = seenBox(x, 800, 600)
    expect(b[0]).toBeCloseTo(100); expect(b[1]).toBeCloseTo(200); expect(b[2]).toBeCloseTo(100 + 800 / 0.04); expect(b[3]).toBeCloseTo(200 + 600 / 0.04)
    expect(seenShare(b, BOX)).toBeCloseTo((19900 * 9800) / (20000 * 10000))
  })
  it('is sorted on the bottom side, where the board runs right to left', () => {
    const x = v(1); x.zoomAt(400, 300, 8)
    const b = seenBox(x, 800, 600)
    expect(b[0]).toBeLessThan(b[2]); expect(b[1]).toBeLessThan(b[3])
    const [cx, cy] = x.toBoard(400, 300)
    expect((b[0] + b[2]) / 2).toBeCloseTo(cx); expect((b[1] + b[3]) / 2).toBeCloseTo(cy)
  })
  it('leaves out what an open panel covers', () => {
    const x = v(); x.zoomAt(400, 300, 4)
    const full = seenBox(x, 800, 600), less = seenBox(x, 800 - 360, 600)
    expect(less[0]).toBeCloseTo(full[0]); expect(less[2]).toBeLessThan(full[2])
  })
  it('share is 0 when the view is off the board', () => {
    expect(seenShare([30000, 0, 40000, 5000], BOX)).toBe(0)
  })
  it('on the minimap it is a rectangle in minimap pixels, at least min pixels wide', () => {
    const f = miniFit(BOX, 300, 140, 0, 4)
    const [x, y, w, h] = miniRect(f, [5000, 2500, 10000, 5000])
    expect(x).toBeCloseTo(toMini(f, 5000, 0)[0]); expect(y).toBeCloseTo(toMini(f, 0, 2500)[1])
    expect(w).toBeCloseTo(5000 * f.s); expect(h).toBeCloseTo(2500 * f.s)
    const [tx, , tw, th] = miniRect(f, [5000, 2500, 5010, 2510], 6)
    expect(tw).toBe(6); expect(th).toBe(6); expect(tx + 3).toBeCloseTo(toMini(f, 5005, 0)[0])
  })
  it('on the bottom side its left edge is the board\'s right', () => {
    const f = miniFit(BOX, 300, 140, 1, 4)
    const [x, , w] = miniRect(f, [5000, 2500, 10000, 5000])
    expect(x).toBeCloseTo(toMini(f, 10000, 0)[0]); expect(w).toBeCloseTo(5000 * f.s)
  })
})

describe('click to move', () => {
  it('a click on the minimap puts that board point in the middle of the free board area', () => {
    for (const side of [0, 1] as const) {
      const x = v(side); x.zoomAt(400, 300, 10); const k = x.k
      const f = miniFit(BOX, 300, 140, side)
      const [X, Y] = toMini(f, 15000, 2000)
      centreOn(x, ...fromMini(f, X, Y), 800 - 360, 600)
      const [sx, sy] = x.toScreen(15000, 2000)
      expect(sx).toBeCloseTo(220); expect(sy).toBeCloseTo(300); expect(x.k).toBe(k)   // never zooms
    }
  })
  it('a click beside the board, in the minimap\'s margin, goes to the nearest board edge', () => {
    const x = v(); x.zoomAt(400, 300, 10)
    const f = miniFit(BOX, 300, 140, 0)
    centreOn(x, ...fromMini(f, 0, -20), 800, 600, BOX)
    const [bx, by] = x.toBoard(400, 300)
    expect(bx).toBeGreaterThanOrEqual(0); expect(by).toBeCloseTo(0)
  })
})

describe('when to show it', () => {
  it('shows once less than about four fifths of the board is on screen, and hides only near the whole board (no flicker at the edge)', () => {
    expect(wantMinimap(1, false)).toBe(false)
    expect(wantMinimap(0.85, false)).toBe(false)
    expect(wantMinimap(0.7, false)).toBe(true)
    expect(wantMinimap(0.85, true)).toBe(true)
    expect(wantMinimap(0.97, true)).toBe(false)
    expect(wantMinimap(0, false)).toBe(true)   // looking at empty space beside the board
  })
  it('is on by default except on a phone', () => {
    expect(minimapDefault(null, false)).toBe(true)
    expect(minimapDefault(null, true)).toBe(false)
    expect(minimapDefault('1', true)).toBe(true)
    expect(minimapDefault('0', false)).toBe(false)
  })
})
