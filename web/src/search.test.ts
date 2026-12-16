import { describe, expect, it } from 'vitest'
import { fixture } from './fixture'
import { buildModel } from './model'
import { search } from './search'
import type { BoardData, Part } from './types'

describe('search', () => {
  it('puts the exact reference first, then references that start with it', () => {
    const parts: Part[] = ['U10', 'CU1', 'U1'].map(r => [r, '', 0, [['1', 0, 0, 10, 10, 0, 0, 0, -1]], []])
    const m = buildModel({ ...fixture, parts })
    expect(search(m, 'u1').parts.map(p => p.ref)).toEqual(['U1', 'U10', 'CU1'])
  })
  it('matches values and signal names, ignoring case', () => {
    const r = search(buildModel(fixture), '10k')
    expect(r.parts.map(p => p.ref)).toEqual(['R5'])
    expect(search(buildModel(fixture), 'a1').signals).toEqual([['A1', 1]])
  })
  it('finds a connector by the name of its port', () => {
    const parts: Part[] = ['CN300', 'U1'].map(r => [r, '', 0, [['1', 0, 0, 10, 10, 0, 0, 0, -1]], []])
    const pinouts = { sources: {}, ports: [{ ref: 'CN300', port: 'serial-db25', name: 'Serial (RS-232)', connector: { type: 'pads' as const }, note: null, checked: null, pins: [] }] }
    expect(search(buildModel({ ...fixture, parts, pinouts }), 'serial').parts.map(p => p.ref)).toEqual(['CN300'])
  })
  it('shows at most 80 of each and says there are more', () => {
    const nets = Array.from({ length: 100 }, (_, i) => 'SIG' + i)
    const r = search(buildModel({ ...fixture, nets } as BoardData), 'sig')
    expect(r.signals.length).toBe(80); expect(r.signalCount).toBe(100); expect(r.more).toBe(true)
    expect(r.signals[1][0]).toBe('SIG1'); expect(r.signals[2][0]).toBe('SIG2')
  })
  it('finds a 74-series part whatever its logic family', () => {
    const vals = ['74FCT244T', '74LS244', 'MC74HCT244N', '74F245', 'SN74ALS244', '2444']
    const parts: Part[] = vals.map((v, i) => ['U' + i, v, 0, [['1', 0, 0, 10, 10, 0, 0, 0, -1]], []])
    const m = buildModel({ ...fixture, parts })
    expect(search(m, '74F244').parts.map(p => p.val)).toEqual(['74FCT244T', '74LS244', 'MC74HCT244N', 'SN74ALS244'])
    expect(search(m, '74244').parts.length).toBe(4)
    expect(search(m, '245').parts.map(p => p.val)).toEqual(['74F245'])
  })
})
