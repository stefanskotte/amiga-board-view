import { describe, expect, it } from 'vitest'
import { drawOrder, groupParts, notPlaced, stageOf, valueOf } from './build'

describe('the stage of a part (low parts first)', () => {
  const cases: [string, string, number][] = [
    ['E251R', '68Ohm', 1], ['R5', '4K7', 1], ['R6', '10K', 1], ['R7', 'Resistor, Chip, 1/8W, 5%, 47 Ohm (1206)', 1],
    ['ER176', 'Fitter, Ferrite, SMT (1206)', 2], ['FB1', '', 2], ['L1', '10uH', 2],
    ['D1', '1N4148', 3], ['D2', '', 3],
    ['E403', '100p', 4], ['EC456', 'Capacitor, SM, MLC, NPO, 100pF (1206)', 4], ['C2', '1uF', 4], ['C4', '4.7uF 16V', 4],
    ['C5', '4.7u', 4], ['C6', '10n', 4], ['C3', '', 4], ['EMI201', '330pF (Type F 331)', 4],
    ['U5', '', 5], ['RP401', '', 5], ['RP1', 'Resistor network', 5], ['U9', 'PLCC84 socket', 5],
    ['Y1', '28.63636MHz', 6], ['Q1', '', 6], ['X1', '', 6],
    ['C900', "Capacitor, SM, Elec. Alum. 47uF 16V 'D'", 7], ['C1', '22uF', 7], ['C8', '1uF Tant', 7],
    ['CN11', '', 8], ['X2', 'LEDCONNECTOR', 8], ['J1', 'Conn_01x03_Male', 8], ['JP3', 'Jumper_2_Bridged', 8],
    ['E112R', '', 1], ['E112C', '', 4], ['E374R', '68', 1], ['ER307', '47', 1], ['R12', '470', 1], ['E231R', 'FB100', 2],
    ['E321R', 'FB 1K', 2], ['E431', 'FERR', 2], ['XC3', '74F32', 5], ['LF1C', '', 2], ['HY1', 'VIDIOT', 5], ['EC300', '', 4],
    ['C12', '47', 4], ['CE160A', '', 7], ['CR501', '', 3], ['FU401', '', 8], ['BAT601', '', 8], ['E502', '47 1/2W', 1],
    ['Q5', '2N3904', 6], ['C77', '.047uF', 4], ['R80', '4.7KOhn', 1],
    ['ZZ1', 'thing', 9],
  ]
  for (const [ref, val, st] of cases) it(`${ref} "${val}" is stage ${st}`, () => expect(stageOf(ref, val)).toBe(st))
})

describe('parts that are not placed', () => {
  it('knows holes, test points and fiducials', () => {
    expect(notPlaced('MT1', '')).toBe(true)
    expect(notPlaced('H2', 'MountingHole_Pad')).toBe(true)
    expect(notPlaced('TP9', '')).toBe(true)
    expect(notPlaced('FID1', '')).toBe(true)
    expect(notPlaced('TOOL1', '')).toBe(true)
    expect(notPlaced('R1', '10K')).toBe(false)
    expect(notPlaced('HY1', '')).toBe(false)
  })
})

describe('value groups', () => {
  const P = (ref: string, val: string) => ({ ref, val })
  it('groups by value, by type without one, and leaves out holes', () => {
    const { groups, skipped } = groupParts([P('R2', '10K'), P('R10', '10K'), P('E5', '10K'), P('C1', '100nF'), P('E9', '100nF'), P('C7', ''), P('C8', ''), P('MT1', '')])
    expect(groups.map(g => [g.key, g.stage, g.refs])).toEqual([['ohm:10000', 1, ['E5', 'R2', 'R10']], ['F:1e-7', 4, ['C1', 'E9']], ['type:4', 4, ['C7', 'C8']]])
    expect(groups[2].label).toBe('Small capacitors, value not in the data')
    expect(groups[2].noValue).toBe(true)
    expect(skipped).toEqual(['MT1'])
  })
  it('puts a value whose parts fall in two stages into the earlier one', () => {
    const { groups } = groupParts([P('C9', '470'), P('R9', '470')])
    expect(groups).toHaveLength(1); expect(groups[0].stage).toBe(1); expect(groups[0].refs).toEqual(['C9', 'R9'])
  })
  it('sorts groups by stage, then value in natural order', () => {
    const { groups } = groupParts([P('C1', '100nF'), P('R1', '10K'), P('R2', '2K2'), P('U1', '')])
    expect(groups.map(g => g.key)).toEqual(['ohm:2200', 'ohm:10000', 'F:1e-7', 'type:5'])
  })
})

describe('drawing order', () => {
  it('draws placed parts first so a placed part never covers an unplaced one', () => {
    const ps = [{ ref: 'A' }, { ref: 'B' }, { ref: 'C' }, { ref: 'D' }]
    expect(drawOrder(ps, new Set(['B', 'D'])).map(p => p.ref)).toEqual(['B', 'D', 'A', 'C'])
  })
})

describe('one reel, one group', () => {
  const P = (ref: string, val: string) => ({ ref, val })
  it('puts plain values that mean the same into one group, named by both spellings', () => {
    const { groups } = groupParts([P('R1', '1K'), P('R2', '1KOhm'), P('R3', '1K Ohm'), P('C1', '100nF'), P('C2', '0.1uF'), P('C3', '100n')])
    expect(groups.map(g => [g.label, g.refs.length])).toEqual([['1K / 1KOhm / 1K Ohm', 3], ['100nF / 0.1uF / 100n', 3]])
  })
  it('keeps values that name a package apart', () => {
    const { groups } = groupParts([P('R1', 'Resistor, Chip, 1/8W, 5%, 1K Ohm (1206)'), P('R2', '1K')])
    expect(groups).toHaveLength(2)
  })
  it('sorts resistors and capacitors by value, not as text', () => {
    const { groups } = groupParts([P('R1', '1MOhm'), P('R2', '1Ohm'), P('R3', '1.02K'), P('R4', '1K'), P('R5', '220')])
    expect(groups.map(g => g.label)).toEqual(['1Ohm', '220', '1K', '1.02K', '1MOhm'])
  })
  it('shows the value first in a long label', () => {
    expect(valueOf('Resistor, Chip, 1/8W, 5%, 2.7K Ohm (1206)')).toBe('2.7K Ohm')
    expect(valueOf('Capacitor, SM, Ceramic, 0.1uF (1206)')).toBe('0.1uF')
    expect(valueOf('74F32')).toBe('')
  })
})
