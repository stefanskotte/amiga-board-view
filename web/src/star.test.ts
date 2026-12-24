import { describe, expect, it } from 'vitest'
import { fixture } from './fixture'
import { buildModel } from './model'
import { centre, hitLine, pair, pairNets, pairStar, segments, star, weight } from './star'
import type { BoardData, Pad } from './types'
import { Viewport } from './view'

const pad = (n: string, x: number, y: number, net: number, L: 0 | 1 | 2 = 0): Pad => [n, x, y, 100, 100, 0, 0, L, net]
// nets: 0 GND (power), 1 A1, 2 B2, 3 C3
const board: BoardData = {
  ...fixture, nets: ['GND', 'A1', 'B2', 'C3'], power: [0],
  parts: [
    ['U1', '74F74', 0, [pad('1', 1000, 1000, 1), pad('2', 1200, 1000, 2), pad('3', 1400, 1000, 0), pad('4', 1600, 1000, -1), pad('5', 1800, 1000, 1)], []],
    ['U2', 'Gary', 0, [pad('1', 3000, 1000, 1), pad('2', 3200, 1000, 2)], []],
    ['U10', '74F245', 1, [pad('1', 1000, 3000, 1, 1)], []],
    ['R5', '10K', 0, [pad('1', 4000, 3000, 0), pad('2', 4200, 3000, 3)], []],
    ['C1', '100nF', 0, [pad('1', 2000, 3000, 0), pad('2', 2200, 3000, 0)], []],
  ],
}
const m = buildModel(board)
const P = (r: string) => m.parts.find(p => p.ref === r)!
const power = new Set(board.power)
const summary = (s: ReturnType<typeof star>) => s.dests.map(d => d.part.ref + ':' + d.nets.map(n => board.nets[n]).join(','))

describe('star view', () => {
  it('links every part that shares a signal, most shared first, power left out and named', () => {
    const s = star(m, P('U1'), { power, withPower: false })
    expect(summary(s)).toEqual(['U2:A1,B2', 'U10:A1'])
    expect(s.left).toEqual([0])
    expect(s.unconnected).toBe(1)
  })
  it('includes power and ground when asked, ties in natural order', () => {
    const s = star(m, P('U1'), { power, withPower: true })
    expect(summary(s)).toEqual(['U2:A1,B2', 'C1:GND', 'R5:GND', 'U10:A1'])
    expect(s.left).toEqual([])
  })
  it('a chosen pin narrows the star to its signal, even a power pin', () => {
    expect(summary(star(m, P('U1'), { power, withPower: false, pin: P('U1').pads[1] }))).toEqual(['U2:B2'])
    const g = star(m, P('U1'), { power, withPower: false, pin: P('U1').pads[2] })
    expect(summary(g)).toEqual(['C1:GND', 'R5:GND']); expect(g.left).toEqual([])
    const nc = star(m, P('U1'), { power, withPower: false, pin: P('U1').pads[3] })
    expect(nc.dests).toEqual([]); expect(nc.unconnected).toBe(1)
  })
  it('a part with only power pins has no lines and says what was left out', () => {
    const s = star(m, P('C1'), { power, withPower: false })
    expect(s.dests).toEqual([]); expect(s.left).toEqual([0]); expect(s.unconnected).toBe(0)
  })
  it('a pin of another part is ignored', () => {
    expect(summary(star(m, P('U1'), { power, withPower: false, pin: P('U2').pads[0] }))).toEqual(['U2:A1,B2', 'U10:A1'])
  })
  it('works without a power list', () => {
    const m2 = buildModel({ ...board, power: undefined })
    expect(summary(star(m2, m2.parts[0], { power: new Set(), withPower: false }))).toEqual(['U2:A1,B2', 'C1:GND', 'R5:GND', 'U10:A1'])
  })
  it('line weight grows with shared signals and is capped', () => {
    expect(weight(1)).toBe(1.5)
    expect(weight(4)).toBeGreaterThan(weight(2))
    expect(weight(1000)).toBe(8)
  })
  it('finds the line under the cursor', () => {
    const v = new Viewport(); v.W = 800; v.H = 600; v.fit(m.box)
    const s = star(m, P('U1'), { power, withPower: false })
    const a = v.toScreen(...centre(P('U1'))), b = v.toScreen(...centre(P('U2')))
    expect(hitLine(s, P('U1'), v, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 3)?.part.ref).toBe('U2')
    expect(hitLine(s, P('U1'), v, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 40)).toBeNull()
  })
  it('lists the pins at the other end', () => {
    const s = star(m, P('U1'), { power, withPower: false })
    expect(s.dests[0].pads.map(d => d.n)).toEqual(['1', '2'])
  })
  it('narrowed to a pin, lines go from that pin to the matching pins', () => {
    const pin = P('U1').pads[2], s = star(m, P('U1'), { power, withPower: false, pin })
    expect(s.pin).toBe(pin)
    expect(segments(s, P('U1')).map(g => [g[0], g[1], g[2], g[3], g[4].part.ref])).toEqual([[1400, 1000, 2000, 3000, 'C1'], [1400, 1000, 2200, 3000, 'C1'], [1400, 1000, 4000, 3000, 'R5']])
  })
  it('a point inside the open part is not on any of its lines', () => {
    const v = new Viewport(); v.W = 800; v.H = 600; v.fit(m.box)
    const s = star(m, P('U1'), { power, withPower: false })
    expect(hitLine(s, P('U1'), v, ...v.toScreen(...centre(P('U1'))))).toBeNull()
  })
})

describe('connections between two parts', () => {
  const rows = (p: ReturnType<typeof pair>) => p.rows.map(r => board.nets[r.net] + ':' + r.a.map(d => d.n).join('+') + '>' + r.b.map(d => d.n).join('+') + (r.power ? ' (power)' : ''))
  it('lists each shared signal pin to pin, power last, and counts the unknown pins on each side', () => {
    const p = pair(m, P('U1'), P('U2'), power)
    expect(rows(p)).toEqual(['A1:1+5>1', 'B2:2>2'])
    expect([p.unknownA, p.unknownB]).toEqual([1, 0])
  })
  it('includes power and ground, marked, after the signals', () => {
    expect(rows(pair(m, P('U1'), P('R5'), power))).toEqual(['GND:3>1 (power)'])
  })
  it('two parts with nothing in common give no rows', () => {
    expect(pair(m, P('U2'), P('C1'), power).rows).toEqual([])
  })
  it('as a star it has the one other part, and draws a line from each pin to its nearest pin on the other part', () => {
    const s = pairStar(pair(m, P('U1'), P('U2'), power), false)
    expect(summary(s)).toEqual(['U2:A1,B2'])
    expect(segments(s, P('U1')).map(g => g.slice(0, 4))).toEqual([[1000, 1000, 3000, 1000], [1800, 1000, 3000, 1000], [1200, 1000, 3200, 1000]])
  })
  it('power lines only when power is shown', () => {
    const p = pair(m, P('U1'), P('R5'), power)
    expect(segments(pairStar(p, false), P('U1'))).toEqual([])
    expect(segments(pairStar(p, true), P('U1')).map(g => g.slice(0, 4))).toEqual([[1400, 1000, 4000, 3000]])
  })
  it('colours each shared signal in turn, power and ground left out', () => {
    expect(pairNets(pair(m, P('U1'), P('U2'), power), ['r', 'g'])).toEqual([{ n: 1, c: 'r' }, { n: 2, c: 'g' }])
    expect(pairNets(pair(m, P('U1'), P('R5'), power), ['r', 'g'])).toEqual([])
    const three = buildModel({ ...board, nets: [...board.nets, 'D4'], parts: [['X1', '', 0, [pad('1', 0, 0, 1), pad('2', 0, 200, 2), pad('3', 0, 400, 4)], []], ['X2', '', 0, [pad('1', 900, 0, 4), pad('2', 900, 200, 2), pad('3', 900, 400, 1)], []]] })
    const X = (r: string) => three.parts.find(p => p.ref === r)!
    expect(pairNets(pair(three, X('X1'), X('X2'), power), ['r', 'g'])).toEqual([{ n: 1, c: 'r' }, { n: 2, c: 'g' }, { n: 4, c: 'r' }])
  })
})
