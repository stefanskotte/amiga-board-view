import { describe, expect, it } from 'vitest'
import { fromSlim, type SlimBoard } from '../mcp/board'
import { questions, readiness, way } from './auto'
import { ending, grade, invented } from './grade'

const m = fromSlim({ format: 1, id: 'fx', nets: ['GND', 'OUT', 'MID', 'ENC', 'LOOSE', '+5V'], power: [0, 5], parts: [
  ['CN1', '', 0, [['1', 2, 1], ['2', 2, 0], ['3', 2, 4], ['4', 2, 5]]], ['E1', '', 0, [['1', 0, 1], ['2', 0, 2]]], ['R1', '1K', 0, [['1', 0, 2], ['2', 0, 3]]],
  ['U1', 'CXA1145', 0, [['1', 0, 3], ['2', 0, 0], ['3', 0, 5]]], ['U2', '', 0, [['1', 0, 0]]]] } as SlimBoard)
const pin = (r: string, n: string) => m.parts.find(p => p.ref === r)!.pads.find(d => d.n === n)!

describe('questions made from a board', () => {
  it('go from a connector to its chip, part by part, and never along a supply or a loose pin', () => {
    expect(way(m, pin('CN1', '1'))!.refs).toEqual(['CN1', 'E1', 'R1', 'U1']); for (const n of ['2', '3', '4']) expect(way(m, pin('CN1', n))).toBeNull()
    expect(questions(m, 'fx')).toEqual([{ id: 'fx:CN1.1', board: 'fx', path: ['CN1', 'E1', 'R1', 'U1'], turns: [{ say: expect.stringContaining('CN1 pin 1 is dead'), must: ['E1', 'R1', 'U1'], next: ['CN1', 'E1', 'R1', 'U1', 'OUT'] }] }])
  })
  it('leave out a signal that comes in over the card edge and that no chip here drives: its source is on another board', () => {
    const chips = (role: string) => ({ sources: {}, on: { U1: 'x' }, kinds: { x: { about: '', src: [], pins: { 1: ['C', role], 2: ['D', 'in'] }, makes: {} } } })
    const b = (role: string, edge: string, more: unknown[] = []) => questions(fromSlim({ format: 1, id: 'c', nets: ['CLK'], power: [], chips: chips(role), parts: [['CN1', '', 0, [['1', 0, 0]]], [edge, '', 0, [['1', 0, 0]]], ['U1', '', 0, [['1', 0, 0]]], ...more] } as unknown as SlimBoard), 'c').map(q => q.id)
    expect(b('in', 'EDGE1')).toEqual([])
    // Made here, not on an edge, not known which way it goes, or with another chip that may drive it: still asked.
    expect(b('out', 'EDGE1')).toEqual(['c:CN1.1']); expect(b('in', 'R1')).toEqual(['c:CN1.1']); expect(b('?', 'EDGE1')).toEqual(['c:CN1.1']); expect(b('in', 'EDGE1', [['U2', '', 0, [['1', 0, 0]]]])).toEqual(['c:CN1.1'])
  })
  it('say what the agent lacks', () => expect(readiness(m, false)).toMatchObject({ chips: 2, chips_without_a_name: ['U2'], ports_with_pin_functions: 0, schematic: false, real_pin_numbers: true }))
})
describe('marking', () => {
  const t = { say: '', must: ['E1', 'R1'], next: ['R1'] }, bad = (s: string, seen = 'E1 R1 U1', turn: object = t) => grade(s, { ...t, ...turn }, m, seen).filter(x => !x.ok).map(x => x.what)
  it('a whole answer passes', () => expect(bad('[[CN1.1]] → [[E1]] → [[R1]] → [[U1.1]]\n\nMeasure first at [[R1.2]].', 'CN1 E1 R1 U1')).toEqual([]))
  it('a missing part, an invented one, one from memory and no measurement are each a fault', () => {
    expect(bad('[[E1]] and R9\n\nGood luck.')).toEqual(['does not name R1', 'names what the board does not have: R9', 'ends with a measurement on the way'])
    expect(bad('[[E1]], [[R1]]', 'E1')).toEqual(['names parts it never looked up: R1'])
    expect(invented('[[U1.9]] [[NOPE]] [[sheet 3]] [[U1.1]] `R9`', m)).toEqual(['U1.9', 'NOPE'])
  })
  it('asking for a measurement the notes have already is a fault', () => {
    expect(bad('[[E1]] [[R1]]\n\nMeasure [[U1.1]] next.', undefined, { next: undefined, not_next: ['U1'] })).toEqual(['asks again for what is known: U1']); expect(bad('[[E1]] [[R1]]\n\nMeasure [[R1.2]]. If it is dead, U1 is not to blame.', undefined, { not_next: ['U1'] })).toEqual([])
  })
  it('E1 is not found in E10, nor R1 in R12', () => expect(bad('E10 R12', 'E10 R12')).toContain('does not name E1, R1'))
  it('one step names the few parts it is about', () => { expect(bad('Measure [[R1.2]] to [[E1.1]].', 'E1 R1', { must: [], one_step: true })).toEqual([]); expect(bad('Hello.', '', { must: [], one_step: true })).toEqual([expect.stringContaining('one step')]) })
  it('nor is a signal whose given name is R0', () => { const b = { format: 1, id: 's', nets: ['Net-(U1-1)'], power: [], parts: [['U1', '', 0, [['1', 0, 0]]]], net_names: [[0, 'R0 (U1 - U1)', 'sheet']] }
    expect(invented('R0 and R9 on [[U1]]', fromSlim(b as unknown as SlimBoard))).toEqual(['R9']) })
  it('nor is a chip pin called R0, on a board where that chip is proved', () => {
    const b = { format: 1, id: 's', nets: ['a'], power: [], parts: [['U1', '', 0, [['1', 0, 0]]]] }, chips = { sources: {}, on: { U1: 'x' }, kinds: { x: { about: '', src: [], pins: { 1: ['R0', 'out'] }, makes: {} } } }
    expect(invented('R0 and R9 on [[U1]]', fromSlim({ ...b, chips } as unknown as SlimBoard))).toEqual(['R9']); expect(invented('R0 on [[U1]]', fromSlim(b as unknown as SlimBoard))).toEqual(['R0'])
  })
  it('a signal called R0 is not a resistor', () => { const s = fromSlim({ format: 1, id: 's', nets: ['/video/r0'], power: [], parts: [['U1', '', 0, [['1', 0, 0]]]] } as SlimBoard); expect(invented('R0 and R9 on [[U1]]', s)).toEqual(['R9']) })
  it('a part of another board counts only when that board was looked up, is linked, and has the part', () => {
    const far = fromSlim({ format: 1, id: 'main', nets: ['CLK', 'GND'], power: [1], parts: [['U204', '74F04', 0, [['6', 0, 0]]], ['U110', '', 0, [['1', 0, 0]]]] } as SlimBoard), on = [{ id: 'main', m: far, seen: 'U204 U110 CLK' }]
    expect(invented('[[main:U204.6]] on [[main:CLK]] also goes to U110; see [[main:sheet 2]]', m, on)).toEqual([])
    expect(invented('[[main:U204]], U110 and R9', m, on)).toEqual(['R9'])                                 // on neither board
    expect(invented('U204 and U110', m, on)).toEqual(['U204', 'U110'])                                    // the answer never says which board
    expect(invented('[[main:U204]] and U110', m, [{ ...on[0], seen: 'U204' }])).toEqual(['U110'])         // there, but not looked up
    expect(invented('[[main:U204]] and [[U110]]', m, on)).toEqual(['U110'])                               // a button that would open this board
    expect(invented('[[main:U999]] [[main:U204.9]]', m, on)).toEqual(['main:U999', 'main:U204.9'])        // not on that board either
    expect(invented('[[main:U204]]', m)).toEqual(['main:U204'])                                           // that board was never looked up
  })
  it('the ending is the last paragraph, or the last list with its heading', () => { expect(ending('a\n\nb')).toBe('b'); expect(ending('a\n\nMeasure:\n- x\n- y')).toBe('Measure:\nx\ny') })
})
