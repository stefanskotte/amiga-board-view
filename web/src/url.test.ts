import { describe, expect, it } from 'vitest'
import { formatHash, parseHash } from './url'

describe('link state in the address', () => {
  it('round-trips board, part and signals', () => {
    const s = { board: 'a4000', part: 'U152', signals: ['_KBRST', 'A(31:0)'] }
    expect(parseHash(formatHash(s))).toEqual(s)
  })
  it('reads an empty hash as nothing', () => {
    expect(parseHash('')).toEqual({})
    expect(parseHash('#')).toEqual({})
  })
  it('keeps an unknown board id for main to check', () => {
    expect(parseHash('#board=a3000')).toEqual({ board: 'a3000' })
  })
  it('ignores unknown keys', () => {
    expect(parseHash('#board=a2000&zoom=3')).toEqual({ board: 'a2000' })
  })
  it('formats nothing as an empty string', () => {
    expect(formatHash({})).toBe('')
  })
  it('keeps the side: bottom is written, top is the default', () => {
    expect(parseHash(formatHash({ board: 'a4000', side: 1 }))).toEqual({ board: 'a4000', side: 1 })
    expect(formatHash({ board: 'a4000', side: 0 })).toBe('#board=a4000')
    expect(parseHash('#side=top')).toEqual({ side: 0 })
    expect(parseHash('#side=sideways')).toEqual({})
  })
  it('keeps a chosen pin, only together with its part', () => {
    expect(parseHash(formatHash({ board: 'a4000', part: 'U152', pin: '12' }))).toEqual({ board: 'a4000', part: 'U152', pin: '12' })
    expect(formatHash({ board: 'a4000', pin: '12' })).toBe('#board=a4000')
    expect(parseHash('#board=a4000&pin=12')).toEqual({ board: 'a4000' })
  })
  it('keeps the schematic sheet, and a schematic on its own', () => {
    expect(parseHash(formatHash({ board: 'a4000', part: 'U152', sheet: 3 }))).toEqual({ board: 'a4000', part: 'U152', sheet: 3 })
    expect(formatHash({ schematic: 'A600_R2', sheet: 2 })).toBe('#schematic=A600_R2&sheet=2')
    expect(parseHash('#schematic=A600_R2&sheet=2')).toEqual({ schematic: 'A600_R2', sheet: 2 })
  })
  it('ignores a sheet that is not a positive number', () => {
    expect(parseHash('#board=a4000&sheet=0')).toEqual({ board: 'a4000' })
    expect(parseHash('#board=a4000&sheet=x')).toEqual({ board: 'a4000' })
  })
  it('keeps the 3D view, and nothing else turns it on', () => {
    expect(formatHash({ board: 'a4000', part: 'U152', view: '3d' })).toBe('#board=a4000&part=U152&view=3d')
    expect(parseHash('#board=a4000&view=3d')).toEqual({ board: 'a4000', view: '3d' })
    expect(parseHash('#board=a4000&view=4d')).toEqual({ board: 'a4000' })
  })
  it('keeps build mode and its open group; repair writes neither', () => {
    expect(formatHash({ board: 'a4000', mode: 'build', group: '100nF' })).toBe('#board=a4000&mode=build&group=100nF')
    expect(parseHash('#board=a4000&mode=build&group=100nF&part=C1')).toEqual({ board: 'a4000', mode: 'build', group: '100nF', part: 'C1' })
    expect(parseHash('#board=a4000&mode=repair&group=100nF')).toEqual({ board: 'a4000' })
    expect(formatHash({ board: 'a4000', group: '100nF' })).toBe('#board=a4000')
  })
})

describe('two parts', () => {
  it('keeps the second part of a pair, only with a first part', () => {
    expect(parseHash('#board=a4000&part=U152&with=U200')).toEqual({ board: 'a4000', part: 'U152', with: 'U200' })
    expect(parseHash('#board=a4000&with=U200')).toEqual({ board: 'a4000' })
    expect(formatHash({ board: 'a4000', part: 'U152', with: 'U200' })).toBe('#board=a4000&part=U152&with=U200')
    expect(formatHash({ board: 'a4000', with: 'U200' })).toBe('#board=a4000')
  })
})
