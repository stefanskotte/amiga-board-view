import { describe, expect, it } from 'vitest'
import { Viewport, WheelZoom, WheelSort, homeward, wheelGesture } from './view'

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

describe('wheel zoom', () => {
  const run = (w: WheelZoom) => { let f = 1, n = 0, r; while ((r = w.step(16))) { f *= r[2]; n++; expect(r.slice(0, 2)).toEqual([10, 20]) } return [f, n] }
  it('eases one mouse notch over several frames to the full step', () => {
    const w = new WheelZoom()
    expect(w.add(10, 20, 100, 0, false, 600)).toBeNull()
    const [f, n] = run(w)
    expect(f).toBeCloseTo(Math.exp(-0.16), 6); expect(n).toBeGreaterThan(3); expect(n).toBeLessThan(40)
    expect(w.step(16)).toBeNull()
  })
  it('adds notches that arrive while easing', () => {
    const w = new WheelZoom(); w.add(10, 20, -100, 0, false, 600); const first = w.step(16)![2]; w.add(10, 20, -100, 0, false, 600)
    expect(first * run(w)[0]).toBeCloseTo(Math.exp(0.32), 6)
  })
  it('passes trackpad scrolling and pinch straight through', () => {
    const w = new WheelZoom()
    expect(w.add(0, 0, 4, 0, false, 600)).toBeCloseTo(Math.exp(-0.0064))
    expect(w.add(0, 0, 3, 0, true, 600)).toBeCloseTo(Math.exp(-0.03))
    expect(w.step(16)).toBeNull()
  })
  it('eases a ctrl+wheel mouse notch like a plain one', () => {
    const w = new WheelZoom(); expect(w.add(10, 20, 100, 0, true, 600)).toBeNull(); expect(run(w)[0]).toBeCloseTo(Math.exp(-0.16), 6)
  })
  it('clear drops what is queued', () => {
    const w = new WheelZoom(); w.add(10, 20, 100, 0, false, 600); w.clear(); expect(w.step(16)).toBeNull()
  })
  it('scales line and page units to pixels', () => {
    const a = new WheelZoom(); a.add(10, 20, 3, 1, false, 600); expect(run(a)[0]).toBeCloseTo(Math.exp(-0.0016 * 99), 6)
    const b = new WheelZoom(); b.add(10, 20, 1, 2, false, 600); expect(run(b)[0]).toBeCloseTo(Math.exp(-0.0016 * 600), 6)
  })
})

describe('fitting a box into the view', () => {
  it('centres the box in the part of the view the panel leaves free', () => {
    const v = new Viewport(); v.W = 1000; v.H = 600
    v.fit([0, 0, 100, 100], 1, 1e9, [400, 0])
    const [x, y] = v.toScreen(50, 50)
    expect(x).toBeCloseTo(300); expect(y).toBeCloseTo(300)
    expect(v.k).toBeCloseTo(6)
  })
  it('uses the whole view with no inset', () => {
    const v = new Viewport(); v.W = 1000; v.H = 600
    v.fit([0, 0, 100, 100], 1)
    expect(v.toScreen(50, 50)[0]).toBeCloseTo(500)
  })
})

describe('wheelGesture', () => {
  it('moves the board with a two-finger trackpad swipe, in pixels, both ways', () => {
    expect(wheelGesture(12, -7, 0, false, 800)).toEqual({ pan: [12, -7] })
    expect(wheelGesture(30, 0, 0, false, 800)).toEqual({ pan: [30, 0] })
  })
  it('zooms on a pinch (Ctrl wheel): fingers apart brings the board closer', () => {
    const r = wheelGesture(0, -10, 0, true, 800) as { zoom: number }
    expect(r.zoom).toBeLessThan(1); expect((wheelGesture(0, 10, 0, true, 800) as { zoom: number }).zoom).toBeGreaterThan(1)
  })
  it('zooms on a mouse wheel notch, in pixels, lines or pages', () => {
    for (const [dy, mode] of [[100, 0], [3, 1], [1, 2]] as const) {
      const r = wheelGesture(0, dy, mode, false, 800) as { zoom: number }
      expect(r.zoom, `${dy} ${mode}`).toBeGreaterThan(1)
    }
    expect((wheelGesture(0, -100, 0, false, 800) as { zoom: number }).zoom).toBeLessThan(1)
  })
})

describe('wheelGesture in 2D', () => {
  it('a swipe pans by the scroll amount, never zooms; a small pinch zooms', () => {
    expect(wheelGesture(0, 6, 0, false, 800)).toEqual({ pan: [0, 6] })
    expect('zoom' in wheelGesture(0, 6, 0, true, 800)).toBe(true)
  })
})

// Recorded on a Mac in Chrome (18 December 2026): a mouse notch is 12-13 px, alone or 38-59 ms apart, rising to 155 when turned fast;
// a two-finger swipe is a stream every 8 ms of 1-10 px, often with a sideways part.
describe('WheelSort: one decision per gesture', () => {
  const run = (s: WheelSort, ev: [number, number, number][]) => { let t = 0; return ev.map(([gap, dx, dy]) => s.gesture(dx, dy, 0, false, 800, t += gap)) }
  it('a mouse wheel turned slowly zooms on every notch, never moves the board', () => {
    for (const g of run(new WheelSort(), [[1000, 0, 12], [700, 0, 13], [650, 0, -13]])) expect('zoom' in g).toBe(true)
  })
  it('a mouse wheel turned fast zooms all the way, including its small first notches', () => {
    const dys = [13, 13, 13, 79, 155, 154, 13, 13]
    for (const g of run(new WheelSort(), dys.map(dy => [38, 0, dy] as [number, number, number]))) expect('zoom' in g).toBe(true)
  })
  it('a two-finger swipe moves the board throughout, even when its momentum sends big steps', () => {
    const ev: [number, number, number][] = [[1000, 0, 1], [8, 0, 2], [8, 1, 2], [8, 1, 3], [8, 0, 10], [8, 0, 60], [8, 0, 120], [9, 0, 4]]
    for (const g of run(new WheelSort(), ev)) expect('pan' in g).toBe(true)
  })
  it('a swipe that starts sideways moves the board whatever its size', () => {
    expect('pan' in new WheelSort().gesture(1, 12, 0, false, 800, 1000)).toBe(true)
  })
  it('after a pause the next gesture is judged afresh: swipe, then mouse', () => {
    const g = run(new WheelSort(), [[1000, 0, 2], [8, 0, 3], [600, 0, 13]])
    expect('pan' in g[0] && 'pan' in g[1] && 'zoom' in g[2]).toBe(true)
  })
  it('a pinch zooms, and a line or page step (a mouse in Firefox) zooms', () => {
    const s = new WheelSort()
    expect('zoom' in s.gesture(0, -3, 0, true, 800, 1000)).toBe(true)
    expect('zoom' in s.gesture(0, 3, 1, false, 800, 2000)).toBe(true)
  })
})

describe('homeward: zooming out brings the 3D pivot back to the board', () => {
  it('leaves the pivot alone when zooming in', () => {
    expect(homeward([50, 0, 0], 200, 150, 600)).toEqual([50, 0, 0])
  })
  it('moves the pivot toward the middle in step with the zoom out', () => {
    const t = homeward([50, 0, 0], 200, 400, 600)   // half way from 200 to the whole-board distance 600
    expect(t[0]).toBeCloseTo(25); expect(t[1]).toBe(0); expect(t[2]).toBe(0)
  })
  it('is back at the middle once the whole board is in view', () => {
    expect(homeward([50, -20, 3], 200, 900, 600)).toEqual([0, 0, 0])
  })
  it('a pivot already past the whole-board distance goes to the middle on zoom out', () => {
    expect(homeward([50, 0, 0], 700, 800, 600)).toEqual([0, 0, 0])
  })
})
