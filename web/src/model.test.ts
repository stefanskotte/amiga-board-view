import { describe, expect, it } from 'vitest'
import { fixture } from './fixture'
import { buildModel, COPPER_ONLY, COPPER_SHORT, pinCount, pinLabel, pinsTitle, powerWords } from './model'

const m = buildModel(fixture)
const u1 = m.parts.find(p => p.ref === 'U1')!

describe('board model', () => {
  it('part box includes the rotated pad extent', () => {
    // pin 2 is rotated 90 degrees: it spans y 900..1100, so the box must too
    expect(u1.bb[1]).toBeLessThanOrEqual(900)
    expect(u1.bb[3]).toBeGreaterThanOrEqual(1100)
    expect(u1.bb[0]).toBe(900)  // pin 1: 1000 - 200/2
  })
  it('lists a net’s pins across parts and its vias', () => {
    expect(m.nets[1].pins.map(p => p.part.ref + '.' + p.n).sort()).toEqual(['R5.1', 'U1.1'])
    expect(m.nets[2].vias).toEqual([[2000, 2000, 60, 2]])
  })
  it('a not-connected pad is in no net', () => {
    expect(m.nets.flatMap(n => n.pins).some(p => p.part.ref === 'R5' && p.n === '2')).toBe(false)
  })
  it('marks through-hole parts', () => {
    expect(u1.th).toBe(true)
    expect(m.parts.find(p => p.ref === 'R5')!.th).toBe(false)
  })
  it('puts each pad in the grid bucket of its centre', () => {
    for (const p of m.parts.flatMap(p => p.pads))
      expect(m.grid.get(Math.floor(p.x / 500) + ',' + Math.floor(p.y / 500))).toContain(p)
  })
  it('board box covers the outline', () => {
    expect(m.box).toEqual([0, 0, 5000, 4000])
  })
  it('keeps the body for the 3D view, and none when the data has none', () => {
    expect(m.parts.find(p => p.ref === 'R5')!.body).toEqual([3000, 2950, 3400, 2950, 3400, 3050, 60, 'chip'])
    expect(u1.body).toBeUndefined()
  })
})

describe('pad numbering', () => {
  const data = (pin_names?: 'file-order') => ({ format: 1 as const, id: 'x', nets: [], tracks: [], vias: [], polys: [], outline: [], parts: [], ...(pin_names ? { pin_names } : {}) })
  it('says pin on a board with pin numbers', () => {
    const m = buildModel(data())
    expect([pinLabel(m, '3'), pinCount(m, 1), pinCount(m, 14), pinsTitle(m)]).toEqual(['Pin 3', '1 pin', '14 pins', 'Pins'])
  })
  it('says pad on a board whose pads are numbered in file order', () => {
    const m = buildModel(data('file-order'))
    expect([pinLabel(m, '3'), pinCount(m, 1), pinCount(m, 14), pinsTitle(m)]).toEqual(['Pad 3', '1 pad', '14 pads', 'Pads'])
  })
})

describe('left-out nets', () => {
  const base = { format: 1 as const, id: 'x', nets: [], tracks: [], vias: [], polys: [], outline: [], parts: [] }
  it('are power and ground where named by hand, inner-plane nets on a copper-only board', () => {
    expect([powerWords(buildModel(base)), powerWords(buildModel({ ...base, copper_only: true }))])
      .toEqual([['Include power and ground', 'power or ground'], ['Include inner-plane nets', 'on inner-plane nets']])
  })
})

describe('copper-only banner', () => {
  it('says a missing line is not proof, in full and in a phone-length line', () => {
    for (const t of [COPPER_ONLY, COPPER_SHORT]) expect(t).toMatch(/missing line is not proof/)
    expect(COPPER_SHORT.length).toBeLessThanOrEqual(60)
  })
})
