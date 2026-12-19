import { describe, expect, it } from 'vitest'
import { fixture } from './fixture'
import { buildModel } from './model'
import { packWiring, partners, seriesKind, shared, through, THROUGH_KEY, throughPref, setThroughPref } from './through'
import type { BoardData, Pad } from './types'

const pad = (n: string, net: number, x = 0): Pad => [n, x, 0, 100, 100, 0, 0, 0, net]
const pins = (nets: number[]) => nets.map((net, i) => pad(String(i + 1), net, i * 100))
// 0 GND, 1 +5V, 2 D0 (CPU side), 3 D0 (RAM side, beyond RP1), 4 D0 beyond R9 (second hop), 5 D1, 6 D1 beyond, 7 X, 8 Y, 9 Z
const NETS = ['GND', '+5V', 'D0', 'Net-(RP1-2)', 'Net-(R9-2)', 'D1', 'Net-(RP1-4)', 'X', 'Y', 'Z', 'W']
const board: BoardData = {
  ...fixture, nets: NETS, power: [0, 1],
  parts: [
    ['U1', '68000', 0, pins([2, 5, 0, 1]), []],
    ['U2', 'RAM', 0, pins([3, 6, 0]), []],
    ['RP1', '47 (isolated, pack)', 0, pins([2, 3, 5, 6, 7, 8, 9, 10]), []],   // adjacent: 1-2 D0, 3-4 D1, 5-6 X-Y, 7-8 Z-W
    ['RP2', '4.7k', 0, pins([1, 2, 5, 7]), []],                                // bussed: pin 1 on +5V
    ['RP3', '1k', 0, pins([2, 7, 8, 9]), []],                                  // nothing known about it
    ['R9', '22', 0, pins([3, 4]), []],                                         // a second hop from D0
    ['R10', '4.7k', 0, pins([2, 1]), []],                                      // a pull-up: its far end is power
    ['FB1', 'ferrite', 0, pins([7, 8]), []],
    ['L1', '10uH', 0, pins([8, 9]), []],
    ['D1', '1N4148', 0, pins([9, 10]), []],
    ['C5', '100n', 0, pins([2, 0]), []],                                       // a capacitor never passes
    ['R11', '10k', 0, pins([5, -1]), []],                                      // far pin unknown or disputed
    ['D2', 'BAV99', 0, pins([7, 8, 0]), []],                                   // three pins: not a two-pin part
    ['ER1', 'Resistor, Chip, 1/8W, 5%, 47 Ohm', 0, pins([10, 9]), []],
    ['E1', '100pF', 0, pins([10, 0]), []],
    ['E2', '', 0, pins([10, 8]), []],
    ['E3', '68Ohm', 0, pins([10, 7]), []],
  ],
  packs: [['RP1', 'adjacent', 'symbol R_Pack04_SIP'], ['RP2', 'bussed', 'symbol R_Network']],
}
const m = buildModel(board)
const P = (r: string) => m.parts.find(p => p.ref === r)!
const power = new Set(board.power)
const N = (s: string) => NETS.indexOf(s)
const o = (depth = 1) => ({ power, packs: packWiring(board), depth })
const hops = (t: ReturnType<typeof through>) => t.hops.map(h => `${h.via.ref}.${h.from.n}-${h.to.n}:${NETS[h.net]}@${h.depth}`)

describe('which parts pass a signal', () => {
  it('knows two-pin series parts by their reference, and E parts only by a value that says what they are', () => {
    expect(['R9', 'FB1', 'L1', 'D1', 'ER1', 'E3'].map(r => seriesKind(P(r)))).toEqual(['resistor', 'ferrite', 'inductor', 'diode', 'resistor', 'resistor'])
    expect(['C5', 'D2', 'E1', 'E2', 'U1'].map(r => seriesKind(P(r)))).toEqual([null, null, null, null, null])
    expect(['RP1', 'RP2', 'RP3'].map(r => seriesKind(P(r)))).toEqual(['pack', 'pack', 'pack'])
  })
  it('pairs a two-pin part pin to pin, and a pack only as its wiring says', () => {
    const r9 = partners(P('R9'), packWiring(board))
    expect(r9 && 'pairs' in r9 && [...r9.pairs].map(([a, b]) => a.n + '-' + b.n)).toEqual(['1-2', '2-1'])
    const rp1 = partners(P('RP1'), packWiring(board))
    expect(rp1 && 'pairs' in rp1 && [...rp1.pairs].map(([a, b]) => a.n + '-' + b.n).slice(0, 4)).toEqual(['1-2', '2-1', '3-4', '4-3'])
    expect(partners(P('RP2'), packWiring(board))).toEqual({ why: expect.stringMatching(/^bussed/) })
    expect(partners(P('RP3'), packWiring(board))).toEqual({ why: expect.stringMatching(/pairing not known/) })
    expect(partners(P('C5'), packWiring(board))).toBeNull()
  })
  it('pairs an opposite pack i with N + 1 - i', () => {
    const b2: BoardData = { ...board, parts: [['RN1', '1K', 0, pins([2, 3, 5, 6, 7, 8, 9, 10]), []]], packs: [['RN1', 'opposite', 's']] }
    const p = partners(buildModel(b2).parts[0], packWiring(b2))
    expect(p && 'pairs' in p && [...p.pairs].map(([a, b]) => a.n + '-' + b.n)).toEqual(['1-8', '2-7', '3-6', '4-5', '5-4', '6-3', '7-2', '8-1'])
  })
  it('says why a terminator or an unfitted pack passes nothing', () => {
    const b2: BoardData = { ...board, packs: [['RP1', 'terminator', 's'], ['RP2', 'unfitted', 's']] }
    expect(partners(P('RP1'), packWiring(b2))).toEqual({ why: expect.stringMatching(/^terminator/) })
    expect(partners(P('RP2'), packWiring(b2))).toEqual({ why: expect.stringMatching(/^not fitted/) })
  })
  it('never pairs pads numbered in file order', () => {
    const b2: BoardData = { ...board, pin_names: 'file-order' }
    expect(partners(buildModel(b2).parts.find(p => p.ref === 'RP1')!, packWiring(b2))).toEqual({ why: expect.stringMatching(/file order/) })
    expect(partners(buildModel(b2).parts.find(p => p.ref === 'R9')!, packWiring(b2))).not.toHaveProperty('why')   // two pins: either way round
  })
})

describe('following a signal through series parts', () => {
  it('goes one hop by default: through the pack to the net beyond, and lists why it stops elsewhere', () => {
    const t = through(m, N('D0'), o())
    expect(hops(t)).toEqual(['RP1.1-2:Net-(RP1-2)@1'])
    const why = Object.fromEntries(t.stops.map(s => [s.part.ref, s.why]))
    expect(why.RP2).toMatch(/^bussed/)
    expect(why.RP3).toMatch(/pairing not known/)
    expect(why.R10).toMatch(/power or ground/)
    expect(why.C5).toBeUndefined()   // a capacitor is not a series part: nothing to say
  })
  it('goes further hop by hop when asked, each hop labelled with its depth and the net it came from', () => {
    const t = through(m, N('D0'), o(2))
    expect(hops(t)).toEqual(['RP1.1-2:Net-(RP1-2)@1', 'R9.1-2:Net-(R9-2)@2'])
    expect(t.hops[1].fromNet).toBe(N('Net-(RP1-2)'))
    expect(t.nets).toEqual([N('Net-(RP1-2)'), N('Net-(R9-2)')])
  })
  it('never goes back, and reaches each net once', () => {
    const t = through(m, N('X'), o(5))
    expect(new Set(t.nets).size).toBe(t.nets.length)
    expect(t.nets).not.toContain(N('X'))
  })
  it('never extends from or into power and ground', () => {
    expect(through(m, N('+5V'), o(3)).hops).toEqual([])
    expect(through(m, N('+5V'), o(3)).stops).toEqual([])
    expect(through(m, N('D0'), o(3)).nets.some(n => power.has(n))).toBe(false)
  })
  it('stops at a pin with no known net (unknown or disputed) and says so', () => {
    const t = through(m, N('D1'), o())
    expect(t.stops.find(s => s.part.ref === 'R11')?.why).toMatch(/no known connection/)
    expect(hops(t)).toEqual(['RP1.3-4:Net-(RP1-4)@1'])
  })
  it('does not extend from a pin with no known net either', () => {
    const b2: BoardData = { ...board, parts: [['R1', '1k', 0, pins([-1, 2]), []], ['R2', '1k', 0, pins([2, 3]), []]], packs: [] }
    const m2 = buildModel(b2)
    expect(through(m2, 2, o()).hops.map(h => h.via.ref)).toEqual(['R2'])
  })
  it('a part with both pins on the net passes nothing', () => {
    const b2: BoardData = { ...board, parts: [['R1', '0', 0, pins([2, 2]), []]], packs: [] }
    expect(through(buildModel(b2), 2, o()).hops).toEqual([])
  })
})

describe('parts two followed signals share', () => {
  it('lists the parts on every followed signal, with the pins on each, chips first', () => {
    const s = shared(m, [N('D0'), N('D1')])
    expect(s.map(x => x.part.ref)).toEqual(['U1', 'RP1', 'RP2'])
    expect(s[0].pins.map(ps => ps.map(d => d.n))).toEqual([['1'], ['2']])
    expect(s[1].pins.map(ps => ps.map(d => d.n))).toEqual([['1'], ['3']])
  })
  it('needs two signals at least, and every one of them', () => {
    expect(shared(m, [N('D0')])).toEqual([])
    expect(shared(m, [N('D0'), N('D1'), N('Z')]).map(x => x.part.ref)).toEqual(['RP1'])
  })
})

describe('the switch is kept like the other view options', () => {
  it('is off by default and remembers the choice and the hops', () => {
    const kv = new Map<string, string>(), s = { getItem: (k: string) => kv.get(k) ?? null, setItem: (k: string, v: string) => void kv.set(k, v) }
    expect(throughPref(s)).toEqual({ on: false, depth: 1 })
    setThroughPref(s, { on: true, depth: 2 })
    expect(kv.get(THROUGH_KEY)).toBeDefined()
    expect(throughPref(s)).toEqual({ on: true, depth: 2 })
    kv.set(THROUGH_KEY, 'garbage'); expect(throughPref(s)).toEqual({ on: false, depth: 1 })
    expect(throughPref(null)).toEqual({ on: false, depth: 1 })
  })
})
