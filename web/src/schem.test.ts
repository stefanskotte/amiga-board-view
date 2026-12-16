import { describe, expect, it } from 'vitest'
import { bus, indexSet, norm, type SchSet } from './schem'

const page = (...words: string[]) => ({ w: 100, h: 100, words: words.map((t, i) => [t, i, 0, i + 1, 1] as [string, number, number, number, number]) })
const set = (...pages: ReturnType<typeof page>[]): SchSet => ({ id: 'S', title: 'S', revision: '', licence: '', credit: '', credit_url: '', pdf_url: '', pages })

describe('names', () => {
  it('normalises case, active-low marks, indexes and ground', () => {
    expect(norm('_dtack')).toBe('DTACK')
    expect(norm('/AS')).toBe('AS')
    expect(norm('!RESET*')).toBe('RESET')
    expect(norm('FC_0')).toBe('FC0')
    expect(norm('_CAS(3)')).toBe('CAS3')
    expect(norm('GROUND')).toBe('GND')
  })
  it('reads bus labels in either order', () => {
    expect(bus('D(31:0)')).toEqual({ base: 'D', lo: 0, hi: 31 })
    expect(bus('_CIPL(0:2)')).toEqual({ base: 'CIPL', lo: 0, hi: 2 })
    expect(bus('EAD(31:8)')).toEqual({ base: 'EAD', lo: 8, hi: 31 })
    expect(bus('U152')).toBeNull()
  })
})

describe('matching a board to its sheets', () => {
  const s = set(page('U152', '_DTACK', 'D(31:0)', 'FC0', 'D12', '1', 'N$12'), page('U152', 'R5'))
  const nets = ['_DTACK', 'D12', 'FC_0', 'N$12', '1', 'D13']
  const refs = ['U152', 'R5', 'D12', 'C9']
  const onNet = [['U152'], ['U152'], ['U152'], [], [], ['U152']]   // the parts on each signal
  const ix = indexSet(s, nets, refs, onNet, true)

  it('finds a part on every sheet it is on, exactly', () => {
    expect(ix.parts.get('U152')).toEqual([{ page: 0, i: 0, exact: true }, { page: 1, i: 0, exact: true }])
    expect(ix.parts.get('C9')).toBeUndefined()
  })
  it('a reference that is also a signal name is only possible', () => {
    expect(ix.parts.get('D12')).toEqual([{ page: 0, i: 4, exact: false }])
  })
  it('the same name is a match; a normalised one or a bus label is possible', () => {
    expect(ix.nets.get(0)).toEqual([{ page: 0, i: 1, exact: true }])
    expect(ix.nets.get(2)).toEqual([{ page: 0, i: 3, exact: false }])
    expect(ix.nets.get(1)).toEqual([{ page: 0, i: 2, exact: false }, { page: 0, i: 4, exact: false }])   // D12 is also a part: possible
    expect(ix.nets.get(5)).toEqual([{ page: 0, i: 2, exact: false }])
  })
  it('generated names and plain numbers never match', () => {
    expect(ix.nets.get(3)).toBeUndefined()
    expect(ix.nets.get(4)).toBeUndefined()
  })
  it('another revision makes everything possible', () => {
    const o = indexSet(s, nets, refs, onNet, false)
    expect(o.parts.get('U152')!.every(h => !h.exact)).toBe(true)
    expect(o.nets.get(0)).toEqual([{ page: 0, i: 1, exact: false }])
  })
  it('a word says what it links to, so a bus label offers every signal on it', () => {
    expect(ix.links(0, 0)).toEqual({ parts: ['U152'], nets: [] })
    expect(ix.links(0, 2)).toEqual({ parts: [], nets: [[1, false], [5, false]] })
    expect(ix.links(0, 4)).toEqual({ parts: ['D12'], nets: [[1, false]] })
    expect(ix.links(0, 5)).toEqual({ parts: [], nets: [] })
  })
  it('a signal name is a match only on a sheet that also shows a part on that signal; elsewhere it may be a pin name', () => {
    const t = set(page('U300', 'DIR'), page('U400', 'DIR'))
    const d = indexSet(t, ['DIR'], ['U300', 'U400'], [['U300', 'U353']], true)
    expect(d.nets.get(0)).toEqual([{ page: 0, i: 1, exact: true }, { page: 1, i: 1, exact: false }])
  })
  it('lists the sheets of a part or signal', () => {
    expect(ix.sheetsOf(ix.parts.get('U152'))).toEqual([0, 1])
  })
})
