import { describe, expect, it } from 'vitest'
import type { BoardMeta } from '../src/types'
import { fromSlim, type SlimBoard } from './board'
import { roleOf } from './roles'
import { ask, boardTools } from './tools'

const slim = { format: 1, id: 'r', nets: ['IN', 'OUT', '_EN', 'GND', '+5V'], power: [3, 4], parts: [
  ['U1', '74LS125', 0, [['1', 0, 2], ['2', 0, 0], ['3', 0, 1], ['7', 0, 3], ['14', 0, 4]]], ['U2', '74LS08', 0, [['1', 0, 0]]], ['CN1', '', 0, [['1', 0, 1]]]],
  chips: { sources: { k: 'a library' }, on: { U1: 'x' }, kinds: { x: { about: 'buffer', src: ['k'], pins: { 1: ['OE', 'in'], 2: ['A', 'in'], 3: ['Y', 'tri'], 7: ['GND', 'supply'], 14: ['VCC', 'supply'] }, makes: { 3: [['2'], ['1']] } } } } } as unknown as SlimBoard
const m = fromSlim(slim)
describe('pin roles', () => {
  it('an output says what it is made from and what switches it', () => expect(roleOf(m, 'U1', '3')).toEqual({ chip_pin: 'Y', role: 'output that can let go (three-state)', comes_from: ['U1.2 A (IN)'], switched_by: ['U1.1 OE (_EN)'] }))
  it('an input says where it goes', () => { expect(roleOf(m, 'U1', '2')?.goes_to).toEqual(['U1.3 Y (OUT)']); expect(roleOf(m, 'U1', '1')?.goes_to).toEqual(['switches U1.3 Y (OUT)']) })
  it('a chip that was not proved has none', () => { expect(roleOf(m, 'U2', '1')).toBeUndefined(); expect(roleOf(m, 'CN1', '1')).toBeUndefined() })
  it('a signal says what voltage to expect, and one that does not tell says nothing', async () => {
    const t = boardTools({ index: async () => [{ id: 'r', name: 'R' } as BoardMeta], board: async () => m }), get = async (s: string) => JSON.parse((await ask(t, 'get_signal', { board: 'r', signal: s })).text).signal
    expect((await get('+5V')).expected_voltage).toBe("5 V (the supply's name)"); expect((await get('OUT')).expected_voltage).toBeUndefined()
  })
  it('the lookups pass them on', async () => {
    const t = boardTools({ index: async () => [{ id: 'r', name: 'R' } as BoardMeta], board: async () => m }), get = async (n: string, a: object) => JSON.parse((await ask(t, n, { board: 'r', ...a })).text)
    const p = await get('get_part', { part: 'U1' }); expect(p.chip).toEqual({ is: 'buffer', pin_roles_from: ['a library'] }); expect(p.pins[2]).toMatchObject({ role: expect.stringContaining('output'), comes_from: ['U1.2 A (IN)'] })
    expect((await get('get_part', { part: 'U2' })).chip).toBeUndefined()
    expect((await get('get_signal', { signal: 'OUT' })).pins).toContain('U1 (74LS125).3 [output that can let go]')
    expect((await get('trace_signal', { from: 'CN1.1' })).ends).toContainEqual(expect.objectContaining({ pin: '3', comes_from: ['U1.2 A (IN)'] }))
  })
})
