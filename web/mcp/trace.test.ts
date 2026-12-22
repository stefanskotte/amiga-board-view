import { existsSync, readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import type { BoardMeta } from '../src/types'
import { AskError, fromSlim, isRail, pinInfo, resolveBoard, resolvePoint, resolveSignal, type SlimBoard } from './board'
import { compare, trace } from './trace'

const meta = (id: string, name: string) => ({ id, name }) as BoardMeta
const boards = [meta('a4000', 'A4000 Rev B'), meta('a500p', 'A500+ Rev 8A.1'), meta('a500-r8a', 'A500 Rev 8A'), meta('a600-r2a', 'A600 Rev 2A'), meta('a4000-r2', 'A4000 Rev 2')]
/** Two outputs from one encoder. RED goes out through R1, a transistor fed by +VOUT, and filter E1; COMP through C1. */
const slim: SlimBoard = {
  format: 1, id: 'fx', nets: ['GROUND', '+VOUT', 'ENC_R', 'Net-(Q1-1)', 'Net-(Q1-2)', 'Net-(CN1-1)', 'ENC_G', 'Net-(Q2-1)', 'Net-(Q2-2)', 'COMP', 'Net-(CN2-1)', '_STERM', 'BUS'],
  power: [0], disputed: [['U1', '9', '_STERM', -1, [['_STERM', 2, ['U1.9', 'U2.1']], ['_IOW', 1, ['U3.4']]]]],
  parts: [
    ['U1', 'CXA1145', 0, [['1', 0, 2], ['2', 0, 6], ['3', 0, 9], ['8', 0, -1], ['9', 0, -1], ['10', 0, 1], ['11', 0, 12]]],
    ['R1', '1K', 0, [['1', 0, 2], ['2', 0, 3]]], ['Q1', '2N3904', 0, [['1', 0, 3], ['2', 0, 4], ['3', 0, 1]]], ['E1', '', 0, [['1', 0, 4], ['2', 0, 5]]],
    ['R2', '1K', 0, [['1', 0, 6], ['2', 0, 7]]], ['Q2', '2N3904', 0, [['1', 0, 7], ['2', 0, 8], ['3', 0, 1]]],
    ['R9', '33K', 0, [['1', 0, 0], ['2', 0, 3]]], ['C1', '220uF', 0, [['1', 0, 9], ['2', 0, 10]]],
    ['CN1', '', 0, [['1', 2, 5], ['2', 2, 8], ['3', 2, 0]]], ['CN2', '', 0, [['1', 2, 10]]], ['RP1', '4x68', 0, [['1', 0, 11], ['2', 0, 12], ['3', 0, -1]]],
  ],
}
const m = fromSlim(slim), P = (q: string) => resolvePoint(m, q)

describe('which board', () => {
  it('takes an id, a name, or the only match', () => {
    expect(resolveBoard(boards, 'a600-r2a').id).toBe('a600-r2a'); expect(resolveBoard(boards, 'Amiga A600').id).toBe('a600-r2a'); expect(resolveBoard(boards, 'A500 rev 8a').id).toBe('a500-r8a')
  })
  it('a revision that is not here is refused, not found inside the model number', () => {
    for (const q of ['A500 Rev 5', 'A600 rev 6', 'A4000 rev 4']) expect(() => resolveBoard(boards, q), q).toThrow(/There is no .* Of that model/)
  })
  it('never picks when several fit: it lists them', () => {
    expect(() => resolveBoard(boards, 'A500')).toThrow(/a500p .*a500-r8a/); expect(() => resolveBoard(boards, 'A4000')).toThrow(/which revision/); expect(() => resolveBoard(boards, 'C64')).toThrow(/No board/)
    expect(() => resolveBoard(boards, ' ')).toThrow(AskError)
  })
})
describe('which pin or signal', () => {
  it('reads U1.1, U1 pin 1 and signal names, with any active-low mark', () => {
    expect(P('U1.1').net).toBe(2); expect(P('u1 pin 1').net).toBe(2); expect(resolveSignal(m, '/sterm')).toBe(11); expect(resolveSignal(m, 'STERM*')).toBe(11); expect(P('+VOUT').net).toBe(1)
  })
  it('says what to ask instead', () => {
    expect(() => P('U1.77')).toThrow(/no pin 77/); expect(() => P('U1')).toThrow(/name one of its pins/); expect(() => P('NOPE')).toThrow(/no signal/)
  })
  it('an unknown pin is unknown and a disputed one gives both sides, never a signal', () => {
    expect(pinInfo(m, P('U1.8').pad!)).toMatchObject({ status: 'unknown', signal: null, why: expect.stringContaining('not proof') })
    expect(pinInfo(m, P('U1.9').pad!)).toMatchObject({ status: 'disputed', signal: null, why: expect.stringMatching(/netlist says _STERM.*_IOW/) })
  })
  it('knows a supply by its name when the board does not list it', () => { expect(isRail(m, 1)).toBe(true); expect(isRail(m, 0)).toBe(true); expect(isRail(m, 2)).toBe(false)
    const sig = fromSlim({ ...slim, nets: ['-AS', '-VMA', '-VSYNC', '-AV', '-12V', 'AGND'], power: [], disputed: [], parts: [] }); expect([0, 1, 2, 3, 4, 5].map(n => isRail(sig, n))).toEqual([false, false, false, true, true, true]) })
})
describe('trace', () => {
  it('goes back through filter, transistor and resistor to the chip, and says what each is', () => {
    const t = trace(m, P('CN1.1'), 6)
    expect(t.signals.map(s => s.signal.id)).toEqual(['Net-(CN1-1)', 'Net-(Q1-2)', 'Net-(Q1-1)', 'ENC_R'])
    expect(t.signals.map(s => s.by?.kind.split(' ')[0])).toEqual([undefined, 'filter,', 'transistor', 'resistor'])
    expect(t.ends.map(e => `${e.part} ${e.pin}`)).toContain('U1 (CXA1145) 1')
  })
  it('a supply is named and never followed, so red does not reach green', () => {
    const t = trace(m, P('CN1.1'), 6)
    expect(t.supplies.map(s => s.supply)).toEqual(expect.arrayContaining(['+VOUT', 'GROUND'])); expect(JSON.stringify(t.signals)).not.toContain('Q2')
  })
  it('does not start from an unknown or disputed pin, run along ground, or cross a pack of unknown wiring', () => {
    for (const q of ['U1.8', 'U1.9']) { const t = trace(m, P(q), 6); expect(t.signals).toEqual([]); expect(t.stopped[0].at).toBe(q) }
    expect(trace(m, P('GROUND'), 6).stopped[0].why).toMatch(/supply or ground/)
    const t = trace(m, P('_STERM'), 6); expect(t.signals).toHaveLength(1); expect(t.stopped[0].why).toMatch(/pairing not known/)
  })
  it('says when it stops at the depth asked for', () => expect(trace(m, P('CN1.1'), 1).stopped.some(s => /Trace from here/.test(s.why))).toBe(true))
})
describe('parts between signals', () => {
  const b = fromSlim({ format: 1, id: 'p', nets: ['GND', 'IN', 'OUT', 'X', 'Y'], power: [0], parts: [
    ['CN1', '', 0, [['1', 2, 2]]], ['E1', '', 0, [['1', 0, 2], ['2', 0, 0], ['3', 0, 1], ['3', 0, 1]]], ['HY1', 'hybrid', 0, [['1', 0, 1], ['2', 0, 3], ['3', 0, 4]]],
    ['E2', '10nF', 0, [['1', 0, 3], ['2', 0, 4]]], ['D1', '', 0, [['1', 0, 4], ['2', 0, 1], ['3', 0, 2]]]] })
  it('a three-pin filter with a grounded pin is passed and said to be one; a hybrid is an end', () => {
    const t = trace(b, resolvePoint(b, 'CN1.1'), 6); expect(t.signals[1].by!.kind).toMatch(/three-pin filter/); expect(t.ends.map(e => e.part)).toContain('HY1 (hybrid)')
  })
  it('a part it cannot pass is reported with its other signals, and a filter that is a capacitor by value is one', () => {
    const t = trace(b, resolvePoint(b, 'X'), 6); expect(t.signals[1].by!.kind).toMatch(/^capacitor/); expect(t.stopped).toEqual([{ at: 'D1.1', why: expect.stringContaining('2 IN, 3 OUT') }])
  })
})
describe('compare', () => {
  it('refuses an unknown, disputed or supply pin: else every part would look suspect', () => {
    for (const q of ['U1.8', 'U1.9']) expect(() => compare(m, [P('CN1.1')], [P(q)], 6)).toThrow(/cannot be compared/)
    expect(() => compare(m, [P('CN1.1')], [P('+VOUT')], 6)).toThrow(/supply or ground/)
  })
  it('red dead, composite alive: the transistor and its supply are on the dead path only, the encoder on both by different pins', () => {
    const c = compare(m, [P('CN1.1')], [P('CN2.1')], 6)
    expect(c.only_on_dead.map(x => x.part)).toEqual(expect.arrayContaining(['Q1 (2N3904)', 'R1 (1K)', 'E1', 'CN1'])); expect(c.on_both).toEqual([{ part: 'U1 (CXA1145)', on: ['CN1.1', 'CN2.1'], pins: ['1 (CN1.1)', '3 (CN2.1)'] }])
    expect(c.supplies_only_on_dead.map(x => x.supply)).toContain('+VOUT')
  })
})
const real = new URL('../../dist/api/_data/a600-r2a.json', import.meta.url)
describe.runIf(existsSync(real))('the A600: no RGB, composite works', () => {
  it('finds the encoder on both paths and the RGB transistors and +VOUT on the dead ones only', () => {
    const a = fromSlim(JSON.parse(readFileSync(real, 'utf8'))), at = (q: string) => resolvePoint(a, q)
    const c = compare(a, ['CN9.3', 'CN9.4', 'CN9.5'].map(at), [at('CN10.2')], 6), refs = (x: { part: string }[]) => x.map(p => p.part.split(' ')[0])
    expect(refs(c.on_both)).toContain('U12'); expect(refs(c.only_on_dead)).toEqual(expect.arrayContaining(['Q231', 'Q232', 'Q233', 'R231A', 'R231B', 'R231C']))
    expect(c.supplies_only_on_dead.map(s => s.supply)).toContain('+VOUT'); expect(JSON.stringify(c.dead[0])).not.toContain('Q232')
  })
})
