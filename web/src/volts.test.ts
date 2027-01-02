import { describe, expect, it } from 'vitest'
import { fromSlim, type SlimBoard } from '../mcp/board'
import { ohms, railName, voltages, voltShort, voltText, voltWhy } from './volts'

type P = [ref: string, val: string, ...nets: (string | [pin: string, net: string])[]]
/** A board from its parts, each with its pins' signals in order; '?' is a pin with no known net. */
function board(parts: P[], more: object = {}, power = ['GND', '+5V', '+12V']) {
  const nets = [...new Set([...power, ...parts.flatMap(p => p.slice(2).map(x => Array.isArray(x) ? x[1] : x as string))])].filter(n => n !== '?')
  const ground: P = ['CN99', '', ...Array<string>(30).fill('GND')]
  const m = fromSlim({ format: 1, id: 't', nets, power: power.map(n => nets.indexOf(n)), ...more,
    parts: [...parts, ground].map(p => [p[0], p[1], 0, p.slice(2).map((x, i) => Array.isArray(x) ? [x[0], 0, nets.indexOf(x[1])] : [String(i + 1), 0, nets.indexOf(x as string)])]) } as unknown as SlimBoard)
  const v = voltages(m); return (n: string) => v.get(nets.indexOf(n))
}
const roles = (kinds: Record<string, Record<string, string>>) => ({ chips: { sources: {}, on: Object.fromEntries(Object.keys(kinds).map(r => [r, r])),
  kinds: Object.fromEntries(Object.entries(kinds).map(([r, k]) => [r, { about: '', src: [], makes: {}, pins: Object.fromEntries(Object.entries(k).map(([n, d]) => [n, ['', d]])) }])) } })

describe('values and names', () => {
  it.each([['4.7K', 4700], ['4K7', 4700], ['1.02K', 1020], ['680 ohm', 680], ['4.7KOhm', 4700], ['68 (isolated, pack)', 68], ['Resistor, Chip, 1/8W, 5%, 1.0K Ohm (1206)', 1000], ['Resistor, SM, 1W, 5%, 20 Ohm (2512)', 20],
    ['10', 10], ['0', 0], ['1M', 1e6], ['1k-10Pin Bus', 1000], ['1 0.5W', 1], ['1kx8', 1000], ['47R_BIG', 47], ['0.47', 0.47]])('%s', (s, r) => expect(ohms(s)).toBeCloseTo(r))
  it.each(['', 'FB200', '22pF', '220/330 Term', '0.1uF', 'Ferrite_Bead', 'empty', '10K NF', 'Resistor, Chip, 1/8W, 5%'])('%s is no resistance', s => expect(ohms(s)).toBeNull())
  it.each([['+5V', 5], ['+5V_USER', 5], ['-12V', -12], ['V3_3', 3.3], ['+3V3', 3.3], ['V12', 12], ['GND', 0], ['GND_AUDIO', 0], ['+5V (U1 - U2)', 5]])('supply %s', (s, v) => expect(railName(s)).toBe(v))
  it.each(['VREF', '+AV', 'VCC', 'AUDIO', '+W177', 'A12', 'V12EN'])('%s does not say its voltage', s => expect(railName(s)).toBeNull())
  it('text', () => expect([2.5, 5, -12, 0.219, 0.0001].map(voltText)).toEqual(['2.5 V', '5 V', '-12 V', '0.22 V', '0 V']))
})
describe('supplies', () => {
  it('VCC is 5 V by the logic on it, and unknown without any', () => {
    expect(board([['U1', '74LS04', 'VCC']], roles({ U1: { 1: 'supply' } }), ['GND', 'VCC'])('VCC')).toMatchObject({ v: 5, kind: 'supply', why: expect.stringContaining('U1') })
    expect(board([['U1', 'XC95144', 'VCC']], {}, ['GND', 'VCC'])('VCC')).toBeUndefined()
  })
  it('behind a bead or a few ohms it is the same supply', () => {
    const v = board([['FB1', '', '+5V', 'A'], ['R1', '4.7', 'A', 'B'], ['EMI1', '470pF', 'B', 'GND', 'C']])
    expect(v('A')).toMatchObject({ v: 5, kind: 'supply' }); expect(v('B')!.why).toContain('4.7 ohm'); expect(v('C')).toMatchObject({ v: 5, kind: 'supply' })
  })
  it('between two supplies at once it is neither', () => expect(board([['R1', '0', '+5V', 'A'], ['R2', '0', '+12V', 'A']])('A')).toBeUndefined())
})
describe('what resistors set', () => {
  const vref: P[] = [['R1', '1.2k', '+5V', 'VREF'], ['R2', '1.2k', 'VREF', 'GND'], ['C1', '4.7uF', 'VREF', 'GND']]
  it('a reference on an op amp input', () => {
    const v = board([...vref, ['U1', 'LF347', 'VREF']], roles({ U1: { 1: 'in' } }))('VREF')!
    expect(v).toMatchObject({ v: 2.5, kind: 'set', others: [] }); expect(voltShort(v)).toBe('2.5 V'); expect(voltWhy(v)).toBe('set by R1 (1.2K) and R2 (1.2K) between +5V and GND')
  })
  it('a chip pin nobody knows is named, not ignored', () => {
    const v = board([...vref, ['U1', '', 'VREF']])('VREF')!
    expect(v).toMatchObject({ kind: 'idle', others: ['U1.1'] }); expect(voltShort(v)).toBe('2.5 V when nothing else drives it'); expect(voltWhy(v)).toContain('Can change it: U1.1')
  })
  it('a ladder of three', () => { const v = board([['R1', '1K', '+12V', 'A'], ['R2', '2K', 'A', 'B'], ['R3', '3K', 'B', 'GND']]); expect(v('A')!.v).toBeCloseTo(10); expect(v('B')!.v).toBeCloseTo(6) })
  it('a pull-up needs no value, a divider does', () => {
    expect(board([['R1', '', '+5V', 'A'], ['CN1', '', 'A']])('A')).toMatchObject({ v: 5, kind: 'idle', others: ['CN1.1'] })
    expect(board([['R1', '', '+5V', 'A'], ['R2', '1K', 'A', 'GND']])('A')).toBeUndefined()
  })
  it('a pull-up behind a series resistor is named as the pull-up, the series resistor as the way to it', () => {
    // a keyboard line: the connector, 47 ohm in series, then the pull-up and the chip
    const v = board([['CN1', '', 'KB'], ['ER1', '47', 'KB', 'KBDAT'], ['R1', '3.3K', 'KBDAT', '+5V'], ['U1', '', 'KBDAT']])
    expect(voltWhy(v('KB')!)).toBe('tied by R1 (3.3K) to +5V, through ER1 (47 ohm). Can change it: CN1.1, U1.1')
    expect(voltWhy(v('KBDAT')!)).toBe('tied by R1 (3.3K) to +5V. Can change it: U1.1, CN1.1')
    expect(v('KB')!.v).toBe(5)
  })
  it('a pack by its wiring; none when that is not known', () => {
    const p: P[] = [['RP1', '4.7k', '+5V', 'A', 'B']]
    expect(board(p, { packs: [['RP1', 'bussed', '']] })('B')!.v).toBe(5); expect(board(p)('B')).toBeUndefined()
  })
})
describe('no voltage where it could mislead', () => {
  const up: P = ['R1', '1K', '+5V', 'A'], down: P = ['R1', '1K', 'GND', 'A']
  it.each<[string, P[], object?]>([
    ['an output always drives it', [up, ['U1', '', 'A']], roles({ U1: { 1: 'out' } })],
    ['a transistor', [up, ['Q1', '', 'B', 'A', 'GND']]],
    ['a diode to ground, which may be a zener or an LED', [up, ['D1', '', 'A', 'GND']]],
    ['a resistor whose other end is not known', [up, ['R2', '1K', 'A', '?']]],
    ['a place that may be empty', [up, ['XR2', '1K', 'A', 'GND']]],
    ['pulled to ground beside a pin that may be a source', [down, ['U1', '', 'A']]],
    ['a pin the netlist and the copper disagree on', [up], { disputed: [['U9', '1', 'A', -1]] }],
    ['a pack of unknown wiring', [up, ['RP1', '1K', 'A', 'GND', 'B']]],
  ])('%s', (_, parts, more) => expect(board(parts, more)('A')).toBeUndefined())
  it('a signal named by hand in board.yaml', () => { const p: P[] = [up, ['R2', '47', 'A', 'B']], v = (more: object) => board(p, more)('B'); expect(v({})!.v).toBe(5); expect(v({ no_volts: [3] })).toBeUndefined() })
  it('a diode to the same supply leaves a pull-up alone', () => expect(board([up, ['D1', '', 'A', '+5V']])('A')).toMatchObject({ v: 5, kind: 'idle', others: ['D1.1'] }))
  it('a filter with something on the far side', () => expect(board([up, ['EMI1', '470pF', 'A', 'GND', 'B'], ['CN1', '', 'B']])('A')).toMatchObject({ kind: 'idle', others: ['CN1.1'] }))
})
