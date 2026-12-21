import { describe, expect, it } from 'vitest'
import { fixture } from './fixture'
import { hitPad, hitPart, hitTrack } from './hit'
import { buildModel } from './model'
import { Viewport } from './view'

const m = buildModel(fixture)
const at = (side: 0 | 1) => { const v = new Viewport(); v.W = 800; v.H = 600; v.fit(m.box); v.setSide(side); return v }

describe('clicking', () => {
  it('finds every pad at its centre on each side where it shows', () => {
    for (const side of [0, 1] as const) {
      const v = at(side)
      for (const p of m.parts.flatMap(p => p.pads)) {
        if (p.L !== 2 && p.L !== side) continue
        expect(hitPad(m, v, ...v.toScreen(p.x, p.y))).toBe(p)
      }
    }
  })
  it('does not find a bottom pad from the top', () => {
    const r5 = m.parts.find(p => p.ref === 'R5')!.pads[0]
    const v = at(0)
    expect(hitPad(m, v, ...v.toScreen(r5.x, r5.y))).toBeNull()
  })
  it('a via gives its net', () => {
    const v = at(0)
    expect(hitTrack(m, v, ...v.toScreen(2000, 2000))).toBe(2)
  })
  it('a point on a top track gives its net, on the top side only', () => {
    expect(hitTrack(m, at(0), ...at(0).toScreen(2000, 1000))).toBe(1)
    expect(hitTrack(m, at(1), ...at(1).toScreen(2000, 1000))).toBe(-1)
  })
  it('a point on a part between its pads gives the part, on the side it is on', () => {
    expect(hitPart(m, at(1), ...at(1).toScreen(3200, 3000))?.ref).toBe('R5')   // inside R5's body box, between its pads
    expect(hitPart(m, at(0), ...at(0).toScreen(3200, 3000))).toBeNull()          // R5 is on the bottom
    expect(hitPart(m, at(0), ...at(0).toScreen(1200, 1000))?.ref).toBe('U1')    // no body box: inside its pads
  })
  it('empty board gives nothing', () => {
    const v = at(0)
    expect(hitPad(m, v, ...v.toScreen(4500, 3500))).toBeNull()
    expect(hitTrack(m, v, ...v.toScreen(4500, 3500))).toBe(-1)
    expect(hitPart(m, v, ...v.toScreen(4500, 3500))).toBeNull()
  })
})

describe('clicking with copper layers hidden', () => {
  const u1 = m.parts.find(p => p.ref === 'U1')!
  it('does not find a pad on a hidden layer, but a through-hole pad while any layer shows', () => {
    const v = at(0), smd = u1.pads[0], th = u1.pads[2]
    expect(hitPad(m, v, ...v.toScreen(smd.x, smd.y), 4, [false, true, false, false])).toBeNull()
    expect(hitPad(m, v, ...v.toScreen(th.x, th.y), 4, [false, true, false, false])).toBe(th)
    expect(hitPad(m, v, ...v.toScreen(th.x, th.y), 4, [false, false, false, false])).toBeNull()
    expect(hitPad(m, v, ...v.toScreen(smd.x, smd.y), 4, [true, false, false, false])).toBe(smd)
  })
  it('does not follow a track on a hidden layer, nor a via with every layer hidden', () => {
    expect(hitTrack(m, at(0), ...at(0).toScreen(2000, 1000), [false, true, false, false])).toBe(-1)
    expect(hitTrack(m, at(0), ...at(0).toScreen(2000, 1000), [true, false, false, false])).toBe(1)
    expect(hitTrack(m, at(0), ...at(0).toScreen(2000, 2000), [false, true, false, false])).toBe(2)
    expect(hitTrack(m, at(0), ...at(0).toScreen(2000, 2000), [false, false, false, false])).toBe(-1)
  })
})
