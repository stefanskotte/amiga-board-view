import { describe, expect, it } from 'vitest'
import { fixture } from './fixture'
import { buildModel } from './model'
import { groundName, pinMarks } from './pinmarks'
import type { BoardData } from './types'

const pins = (xs: { part: { ref: string }; n: string }[]) => xs.map(d => d.part.ref + '.' + d.n).sort()

describe('ground names', () => {
  it('knows GND and GROUND and their variants', () => {
    for (const n of ['GND', 'GROUND', 'GNDA', 'GND_AUDIO', 'T_GND', 'AGND', 'DGND', 'VSS', 'Earth']) expect(groundName(n)).toBe(true)
  })
  it('does not take signals that only contain the letters', () => {
    for (const n of ['A1', '+5V', 'UNEARTHED', 'VCC', '_GNDSENSE_X1', 'BACKGROUND', 'Net-(U8-Pad5)', 'unconnected-(J1-Pad19)']) expect(groundName(n)).toBe(false)
  })
})

describe('ground and unconnected pins', () => {
  it('marks every pin on a ground net', () => {
    const k = pinMarks(buildModel(fixture))
    expect(pins(k.gnd)).toEqual(['CU1.1', 'U1.3'])
  })
  it('a pin with no net is unknown, never unconnected', () => {
    const k = pinMarks(buildModel(fixture))
    expect(pins(k.nc)).not.toContain('R5.2')
    expect(k.unknown).toBe(1)
  })
  it('a net with one pin and no copper beyond the pad is unconnected', () => {
    const d: BoardData = { ...fixture, nets: [...fixture.nets, 'unconnected-(U1-Pad9)', 'LONE'],
      parts: [...fixture.parts, ['U9', 'X', 0, [['9', 4500, 3500, 100, 100, 0, 0, 0, 3], ['8', 4500, 3700, 100, 100, 0, 0, 0, 4]], []]],
      tracks: [...fixture.tracks, [4, [4500, 3700, 4800, 3700, 50], [], [], []]] }
    const k = pinMarks(buildModel(d))
    expect(pins(k.nc)).toEqual(['U9.9'])   // LONE has a track leaving the pad: it goes somewhere the data does not say
  })
  it('a net with one pin and a via is not unconnected', () => {
    const d: BoardData = { ...fixture, nets: [...fixture.nets, 'LONE'],
      parts: [...fixture.parts, ['U9', 'X', 0, [['9', 4500, 3500, 100, 100, 0, 0, 0, 3]], []]], vias: [...fixture.vias, [4600, 3500, 60, 3]] }
    expect(pinMarks(buildModel(d)).nc).toEqual([])
  })
  it('on a copper-only board nothing is called unconnected', () => {
    const d: BoardData = { ...fixture, copper_only: true, nets: [...fixture.nets, 'Net-(U9-Pad9)'],
      parts: [...fixture.parts, ['U9', 'X', 0, [['9', 4500, 3500, 100, 100, 0, 0, 0, 3]], []]] }
    const k = pinMarks(buildModel(d))
    expect(k.nc).toEqual([]); expect(k.ncKnown).toBe(false)
  })
  it('a ground name the board does not list as power still counts only when it is plain GND or GROUND', () => {
    const d: BoardData = { ...fixture, nets: ['GND_SENSE_ISH', 'A1', 'B2'], power: [] }
    expect(pinMarks(buildModel(d)).gnd).toEqual([])
    const e: BoardData = { ...fixture, nets: ['T_GND', 'A1', 'B2'], power: [0] }
    expect(pins(pinMarks(buildModel(e)).gnd)).toEqual(['CU1.1', 'U1.3'])
  })
  it('is worked out once per board', () => {
    const m = buildModel(fixture)
    expect(pinMarks(m)).toBe(pinMarks(m))
  })
})
