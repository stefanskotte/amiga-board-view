import { describe, expect, it } from 'vitest'
import { bestHit, netNearPart, bus, findText, indexSet, norm, type SchSet } from './schem'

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
    expect(ix.parts.get('U152')).toMatchObject([{ page: 0, i: 0, exact: true }, { page: 1, i: 0, exact: true }])
    expect(ix.parts.get('C9')).toBeUndefined()
  })
  it('a reference that is also a signal name is only possible', () => {
    expect(ix.parts.get('D12')).toMatchObject([{ page: 0, i: 4, exact: false }])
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

describe('which place a part opens at', () => {
  const w = (t: string, x: number, y: number): [string, number, number, number, number] => [t, x, y, x + 6 * t.length, y + 8]
  // as on the A4000 sheet 4: the power block's "U176" with "POWER" touching it underneath; the chip's U176 with its value a gap below
  const s = set({ w: 600, h: 400, words: [w('U176', 10, 10), w('POWER', 8, 16), w('U176', 300, 200), w('HN62402', 300, 213)] },
                { w: 600, h: 400, words: [w('U176', 50, 50)] })
  const ix = indexSet(s, [], ['U176'], [], true)
  it('a reference standing alone wins over one inside a longer label', () => {
    expect(ix.parts.get('U176')!.map(h => h.alone)).toEqual([false, true, true])
    expect(bestHit(ix.parts.get('U176'), 0)).toMatchObject({ page: 0, i: 2 })
  })
  it('on the sheet shown first, else the first sheet with a standalone one', () => {
    expect(bestHit(ix.parts.get('U176'), 1)).toMatchObject({ page: 1, i: 0 })
    const only = indexSet(set({ w: 600, h: 400, words: [w('U176', 10, 10), w('POWER', 40, 10)] },   // a word right beside it counts too
      { w: 600, h: 400, words: [w('U176', 50, 50)] }), [], ['U176'], [], true)
    expect(bestHit(only.parts.get('U176'), 0)).toMatchObject({ page: 1, i: 0 })
    expect(bestHit(undefined, 0)).toBeUndefined()
  })
})

describe('finding text on the sheets', () => {
  const W = (t: string, x: number, y: number) => [t, x, y, x + 10, y + 5] as [string, number, number, number, number]
  const s = set({ w: 100, h: 100, words: [W('_KBRST', 50, 40), W('U152', 10, 10), W('kbrst', 5, 40)] }, { w: 100, h: 100, words: [W('KBRST2', 0, 0)] })
  it('finds any text on any sheet, case ignored, in reading order', () => {
    expect(findText(s, 'kbrst')).toEqual([[0, 2], [0, 0], [1, 0]])
  })
  it('finds nothing for an empty search', () => { expect(findText(s, '  ')).toEqual([]) })
})

describe('a pin opens its signal by its own part', () => {
  const w = (t: string, x: number, y: number): [string, number, number, number, number] => [t, x, y, x + 6 * t.length, y + 8]
  // the signal is labelled on the expansion connector's sheet (first) and twice on the chip's sheet, once far from it
  const s = set({ w: 600, h: 400, words: [w('CN600', 10, 10), w('_RESET', 40, 30)] },
                { w: 600, h: 400, words: [w('_RESET', 550, 380), w('U150', 100, 100), w('_RESET', 130, 110)] })
  const ix = indexSet(s, ['_RESET'], ['CN600', 'U150'], [['CN600', 'U150']], true)
  it("goes to the label nearest the part on the part's sheet, not to the first sheet with the signal", () => {
    expect(netNearPart(s, ix.nets.get(0), ix.parts.get('U150'), 0)).toMatchObject({ page: 1, i: 2 })
  })
  it('falls back to the sheet shown, then the first, when the part is not on any sheet', () => {
    expect(netNearPart(s, ix.nets.get(0), undefined, 1)).toMatchObject({ page: 1 })
    expect(netNearPart(s, ix.nets.get(0), ix.parts.get('U999'), 0)).toMatchObject({ page: 0, i: 1 })
    expect(netNearPart(s, undefined, ix.parts.get('U150'), 0)).toBeUndefined()
  })
})
