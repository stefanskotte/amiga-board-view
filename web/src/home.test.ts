import { describe, expect, it } from 'vitest'
import { defaultBoard, groupBoards, labelOf, machineOf, originOf, splitName, tagOf, titleOf } from './home'

describe('machineOf', () => {
  it('puts each board under the machine it is for', () => {
    const cases: [string, string][] = [
      ['A500 Rev 8A', 'A500'], ['A500+ (Rämixx500)', 'A500'], ['A600 Rev 2A', 'A600'], ['A1200 Rev 2B', 'A1200'],
      ['ReAmiga 1200 Rev 1.7', 'A1200'], ['A1200 Rev 1D.4 clone (John Hertell)', 'A1200'], ['A2000 Rev 6.2', 'A2000'],
      ['A3000 Rev 9.4 (ReAmiga)', 'A3000'], ['A4000 Rev B', 'A4000'], ['A4000D Rev 2', 'A4000'], ['ReAmiga 4000CR', 'A4000'],
      ['A4000T Rev 4', 'A4000T'], ['CD32 Rev 4.1', 'CD32'], ['ReCD32', 'CD32'], ['A2386SX Rev 1.0', 'Expansions'],
      ['A4092 Rev C', 'Expansions'], ['ReA4091 Rev 4', 'Expansions'], ['ReA4091 Mini', 'Expansions'], ['A3000 daughterboard Rev 9', 'Expansions'],
    ]
    for (const [n, m] of cases) expect(machineOf(n), n).toBe(m)
  })
})

describe('originOf', () => {
  it("says what a board is from its own description", () => {
    expect(originOf('Original Commodore board')).toBe('Commodore original')
    expect(originOf('Original Commodore board, marked beta by its author')).toBe('Commodore original')
    expect(originOf('Open remake: some parts differ from the original')).toBe('Remake')
    expect(originOf('Replica of the original board')).toBe('Remake')
    expect(originOf('Clone of the Commodore A1200 Rev 1D.4: untested, may differ from the original')).toBe('Clone')
    expect(originOf('Open design: a re-creation of the A4091 SCSI-2 card')).toBe('Open design')
    expect(originOf('Something else')).toBe('')
  })
})

describe('groupBoards', () => {
  it('lists machines in the usual order, Commodore originals first within each', () => {
    const b = (id: string, name: string, kind: string) => ({ id, name, kind })
    const g = groupBoards([b('x', 'ReCD32', 'Open remake'), b('a', 'A1200 Rev 2B', 'Original Commodore board'),
      b('r', 'ReAmiga 1200 Rev 1.0', 'Open remake'), b('o', 'A500 Rev 8A', 'Original Commodore board'), b('c', 'CD32 Rev 3', 'Original Commodore board')])
    expect(g.map(([m, l]) => [m, l.map(x => x.id)])).toEqual([['A500', ['o']], ['A1200', ['a', 'r']], ['CD32', ['c', 'x']]])
  })
  it('puts a clone of an original next to the originals, before the remakes', () => {
    const b = (id: string, name: string, kind: string) => ({ id, name, kind })
    const g = groupBoards([b('r', 'ReAmiga 1200 Rev 1.0', 'Open remake'), b('k', 'A1200 Rev 1D.4 clone', 'Clone of the A1200'), b('a', 'A1200 Rev 2B', 'Original Commodore board')])
    expect(g[0][1].map(x => x.id)).toEqual(['a', 'k', 'r'])
  })
})

describe('tagOf', () => {
  it('shortens what a board is to one word for its link', () => {
    expect(tagOf('Original Commodore board, marked beta by its author')).toBe('Original')
    expect(tagOf('Open remake: some parts differ from the original')).toBe('Remake')
    expect(tagOf('Clone of the Commodore A1200 Rev 1D.4')).toBe('Clone')
    expect(tagOf('Open design: a re-creation of the A4091 SCSI-2 card')).toBe('Open design')
    expect(tagOf('Something else')).toBe('')
  })
})

describe('titleOf', () => {
  it("gives a board link's tooltip: its own description and what it has", () => {
    expect(titleOf({ kind: 'Open remake: some parts differ from the original', schematic: 'A500', ports: true }, false))
      .toBe('Open remake: some parts differ from the original. Has the schematic and port pinouts.')
    expect(titleOf({ kind: 'Original Commodore board' }, false)).toBe('Original Commodore board.')
    expect(titleOf({ kind: 'Original Commodore board', schematic: 'A500' }, true)).toBe('Original Commodore board.')
  })
})

describe('splitName', () => {
  it('keeps a board name whole and puts its bracketed note on a second line', () => {
    expect(splitName('A1200 Rev 1D.4 clone (John Hertell)')).toEqual(['A1200 Rev 1D.4 clone', 'John Hertell'])
    expect(splitName('A4770 Cheetah (prototype)')).toEqual(['A4770 Cheetah', 'prototype'])
    expect(splitName('A500 Rev 8A')).toEqual(['A500 Rev 8A', ''])
  })
})

describe('labelOf', () => {
  it("reads a board link aloud with pauses: name, what it is, port pinouts", () => {
    expect(labelOf({ name: 'A2000 Rev 6.2', kind: 'Open remake', ports: true })).toBe('A2000 Rev 6.2, Remake, has port pinouts')
    expect(labelOf({ name: 'A500 Rev 8A', kind: 'Original Commodore board' })).toBe('A500 Rev 8A, Original')
  })
})

describe('defaultBoard', () => {
  const bs = [
    { id: 'rea', name: 'ReAmiga 1200 Rev 1.0', kind: 'Open remake' },
    { id: 'a500', name: 'A500 Rev 8A', kind: 'Original Commodore board' },
    { id: 'a4000', name: 'A4000 Rev B', kind: 'Open remake' },
  ]
  it('is the last board opened', () => { expect(defaultBoard(bs, bs[2])?.id).toBe('a4000') })
  it('else the first board on the page, not the first in the file', () => { expect(defaultBoard(bs, null)?.id).toBe('a500') })
  it('ignores a last board that is no longer listed', () => { expect(defaultBoard(bs, { id: 'gone', name: 'X', kind: '' })?.id).toBe('a500') })
  it('is nothing with no boards', () => { expect(defaultBoard([], null)).toBeNull() })
})
