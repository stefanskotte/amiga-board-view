import { afterEach, describe, expect, it } from 'vitest'
import shared from '../../tests/generated_names.json'
import { displayName, joinsText, netLong, generated, netSearch, netText, partName, refBoth, refText, setFriendly, suggestion, suggestUrl, nameFormUrl, partNumberUrl, ISSUES } from './names'
import { buildModel } from './model'
import { search } from './search'
import type { BoardData } from './types'

const board = (over: Partial<BoardData> = {}): BoardData => ({
  format: 1, id: 'a600-r2a', nets: ['_ACK', 'Net-(D572-1)', 'Net-(CN7-10)', 'Net-(R1-1)', 'GND'], tracks: [], vias: [], polys: [], outline: [],
  parts: [
    ['U7', 'CIA 8520', 0, [['26', 0, 0, 10, 10, 0, 0, 0, 1]], []],
    ['D572', '', 0, [['1', 100, 0, 10, 10, 0, 0, 0, 1], ['2', 200, 0, 10, 10, 0, 0, 0, 2]], []],
    ['CN7', 'DB25', 0, [['10', 300, 0, 10, 10, 0, 0, 2, 2]], []],
    ['R1', '1K', 0, [['1', 400, 0, 10, 10, 0, 0, 0, 3]], []],
  ],
  net_names: [[1, '_ACK (U7 - D572)', 'checked by a repairer'], [2, '_ACK (D572 - CN7)', 'schematic A600 Rev 2, page 8']],
  suggest: [[3, 'XCLK', 7, 10.5, 20.25]], suggest_same_revision: false,
  pinouts: { sources: {}, ports: [{ ref: 'CN7', port: 'parallel', name: 'Parallel port', connector: 'DB25', note: null, checked: null, pins: [] }] } as unknown as BoardData['pinouts'],
  part_names: [['U7', 'Odd CIA', 'schematic A600 Rev 2, page 8'], ['R1', 'Pull-up', 'measured']],
  ...over,
})
afterEach(() => setFriendly(false))

describe('generated names', () => {
  it('agrees with tools/net_names.py on the shared examples', () => {
    for (const n of shared.generated) expect(generated(n), n).toBe(true)
    for (const n of shared.named) expect(generated(n), n).toBe(false)
  })
})

describe('display names', () => {
  it('puts the display name first and keeps the original after it', () => {
    const d = board()
    expect(displayName(d, 1)).toBe('_ACK (U7 - D572)')
    expect(netText(d, 1)).toBe('_ACK (U7 - D572) · Net-(D572-1)')
    expect(netText(d, 0)).toBe('_ACK')
    expect(displayName(d, 3)).toBeNull()
  })
  it('keeps the two sides of a split signal as two nets with two names', () => {
    const d = board()
    expect(displayName(d, 1)).not.toBe(displayName(d, 2))
    expect(buildModel(d).nets[1].pins.map(p => p.part.ref)).toEqual(['U7', 'D572'])
  })
  it('search matches the display name and the original', () => {
    const m = buildModel(board())
    expect(search(m, 'D572 - CN7').signals.map(s => s[1])).toEqual([2])
    expect(search(m, 'Net-(CN7').signals.map(s => s[1])).toEqual([2])
    expect(search(m, '_ack').signals.map(s => s[1]).sort()).toEqual([0, 1, 2])
    expect(netSearch(board(), 2)).toContain('Parallel port')
  })
})

describe('suggestions', () => {
  it('says what the schematic suggests, never as the name, and only where there is no display name', () => {
    const d = board()
    expect(suggestion(d, 3)?.text).toBe('The schematic, for another revision, suggests XCLK (page 8); not confirmed.')
    expect(displayName(d, 3)).toBeNull(); expect(netText(d, 3)).toBe('Net-(R1-1)')
    expect(suggestion(board({ suggest: [[1, 'X', 0, 0, 0]] }), 1)).toBeNull()
    expect(suggestion(board({ suggest_same_revision: true }), 3)?.text).toBe('The schematic suggests XCLK (page 8); not confirmed.')
  })
  it('opens the name form filled in, with the suggestion as the name', () => {
    const u = new URL(suggestUrl(board(), 'A600 Rev 2A', 3, ['R1.1']))
    expect(u.origin + u.pathname).toBe(ISSUES)
    expect(u.searchParams.get('template')).toBe('name.yml')
    expect(u.searchParams.get('title')).toBe('Name: A600 Rev 2A Net-(R1-1)')
    expect(u.searchParams.get('board')).toBe('A600 Rev 2A (a600-r2a)')
    expect(u.searchParams.get('net')).toBe('Net-(R1-1)')
    expect(u.searchParams.get('name')).toBe('XCLK')
    expect(u.searchParams.get('note')).toContain('Pins (1): R1.1')
  })
  it('keeps the URL short with many pins', () => {
    const pins = Array.from({ length: 500 }, (_, i) => 'U' + i + '.' + i)
    const u = suggestUrl(board(), 'B', 3, pins); expect(u.length).toBeLessThan(6200)
    expect(new URL(u).searchParams.get('note')).toContain('and 480 more')
    expect(nameFormUrl('B', 'b', 'X', '', 'x'.repeat(20000)).length).toBeLessThan(6200)
  })
})

describe('part numbers', () => {
  it('opens the part number form with the board, the part and its pins, the number left to type', () => {
    const u = new URL(partNumberUrl(board(), 'A600 Rev 2A', 'U25', '24 pins')), q = u.searchParams
    expect(u.href.startsWith(ISSUES + '?')).toBe(true)
    expect([q.get('template'), q.get('title'), q.get('board'), q.get('part'), q.get('note'), q.get('number')]).toEqual(['part.yml', 'Part number: A600 Rev 2A U25', 'A600 Rev 2A (a600-r2a)', 'U25', '24 pins', null])
  })
})

describe('friendly names', () => {
  it('off: everything as it was', () => {
    const d = board()
    expect(refText(d, 'U7')).toBe('U7'); expect(refText(d, 'CN7')).toBe('CN7'); expect(refBoth(d, 'U7')).toBe('U7')
    expect(displayName(d, 2)).toBe('_ACK (D572 - CN7)')
  })
  it('on: chips and connectors by name, inside net names too; passives keep their reference', () => {
    setFriendly(true); const d = board()
    expect(refText(d, 'U7')).toBe('Odd CIA'); expect(refText(d, 'CN7')).toBe('Parallel port')
    expect(refText(d, 'D572')).toBe('D572'); expect(refText(d, 'R1')).toBe('R1')
    expect(partName(d, 'R1')).toBeNull()   // a passive never takes one, even if a file names it
    expect(displayName(d, 2)).toBe('_ACK (D572 - Parallel port)')
    expect(displayName(d, 1)).toBe('_ACK (Odd CIA - D572)')
    expect(refBoth(d, 'U7')).toBe('Odd CIA (U7)')
  })
  it('search finds a part by its friendly name', () => {
    expect(search(buildModel(board()), 'odd cia').parts.map(p => p.ref)).toEqual(['U7'])
  })
})

describe('an unnamed net', () => {
  const pad = (n: string, net: number) => [n, 0, 0, 10, 10, 0, 0, 0, net] as BoardData['parts'][number][3][number]
  const wide = () => board({ parts: [...board().parts, ['U5', '', 0, [pad('14', 3), pad('2', 3)], []], ['C9', '', 0, [pad('1', 3)], []], ['R12', '', 0, [pad('2', 3)], []]] })
  it('is named by the part pins it joins: chips first, a few, then how many more', () => {
    expect(joinsText(wide(), 3)).toBe('U5 pin 2, U5 pin 14, C9 pin 1 +2 more')
    expect(netLong(wide(), 3)).toBe('unnamed net: U5 pin 2, U5 pin 14, C9 pin 1 +2 more · Net-(R1-1)')
  })
  it('leaves out the pin it is seen from', () => {
    expect(joinsText(wide(), 3, { ref: 'U5', pin: '2' })).toBe('U5 pin 14, C9 pin 1, R1 pin 1 +1 more')
    expect(netLong(board(), 3, { ref: 'R1', pin: '1' })).toBe('unnamed net: only this pin · Net-(R1-1)')
  })
  it('says pad on boards numbered in file order', () => {
    expect(joinsText(wide(), 3, undefined, 2).startsWith('U5 pin 2, U5 pin 14 +3')).toBe(true)
    expect(joinsText({ ...wide(), pin_names: 'file-order' }, 3, undefined, 1)).toBe('U5 pad 2 +4 more')
  })
  it('keeps named nets and display names as they are', () => {
    expect(netLong(wide(), 0)).toBe('_ACK')
    expect(netLong(wide(), 1)).toBe('_ACK (U7 - D572) · Net-(D572-1)')
    expect(netLong(wide(), -1)).toBe('no known connection')
  })
})
