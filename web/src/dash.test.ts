import { describe, expect, it } from 'vitest'
import { farDash } from './dash'

describe('farDash', () => {
  // round caps add half the line width at each end of every dash, so the gap you see is gap - width
  for (const px of [1, 0.1, 0.01, 0.002]) for (const w of [0.2, 1, 2, 10, 30]) {
    const width = Math.max(w, 2 * px)
    it(`keeps a visible gap on a ${w}-wide line at ${px} per pixel`, () => {
      const [, gap] = farDash(width, px)
      expect(gap - width).toBeGreaterThanOrEqual(4 * px - 1e-9)        // at least 4 screen pixels
      expect(gap - width).toBeGreaterThanOrEqual(0.5 * width - 1e-9)   // and in step with the line as it grows
    })
  }
  it('looks as before on thin lines: 6 on, 5 off in screen pixels', () => {
    const [d, g] = farDash(0.5, 1)
    expect(d + 0.5).toBeCloseTo(6.5); expect(g - 0.5).toBeCloseTo(5)
  })
})
