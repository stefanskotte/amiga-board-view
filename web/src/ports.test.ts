import { describe, expect, it } from 'vitest'
import { faceLayout, viewLabel, statusText, netName, sheetName, sheetLine, boardNet } from './ports'
import type { Port } from './types'

const at = (l: ReturnType<typeof faceLayout>, n: string) => { const p = l!.find(q => q.n === n)!; return [p.x, p.y] }

describe('D-sub face layout', () => {
  const db9m = { type: 'dsub', pins: 9, gender: 'male' } as const
  it('male, looking into the port: pin 1 top left, 5 top right, 6 bottom left, 9 bottom right', () => {
    const l = faceLayout(db9m, null, 'face')
    expect(at(l, '1')).toEqual([0, 0]); expect(at(l, '5')).toEqual([4, 0])
    expect(at(l, '6')).toEqual([0.5, 1]); expect(at(l, '9')).toEqual([3.5, 1])
  })
  it('female, looking into the socket, mirrors it: pin 1 top right', () => {
    const l = faceLayout({ ...db9m, gender: 'female' }, null, 'face')
    expect(at(l, '1')).toEqual([4, 0]); expect(at(l, '5')).toEqual([0, 0]); expect(at(l, '6')).toEqual([3.5, 1])
  })
  it('from behind is the mirror of the face', () => {
    expect(at(faceLayout(db9m, null, 'back'), '1')).toEqual([4, 0])
    expect(at(faceLayout({ ...db9m, gender: 'female' }, null, 'back'), '1')).toEqual([0, 0])
  })
  it('DB25 has 13 pins on the wide row and 12 below; DB23 has 12 and 11', () => {
    const l25 = faceLayout({ type: 'dsub', pins: 25, gender: 'male' }, null, 'face')!
    expect(l25.filter(p => p.y === 0).length).toBe(13); expect(at(l25, '14')).toEqual([0.5, 1])
    const l23 = faceLayout({ type: 'dsub', pins: 23, gender: 'male' }, null, 'face')!
    expect(l23.filter(p => p.y === 0).length).toBe(12); expect(at(l23, '13')).toEqual([0.5, 1])
  })
})

describe('headers are drawn from the board pads', () => {
  const pads = [{ n: '1', x: 1000, y: 500 }, { n: '2', x: 1000, y: 754 }, { n: '3', x: 1254, y: 500 }, { n: '0', x: 0, y: 0 }]
  it('from above the board the pads keep their places; from below they mirror; other pads are left out', () => {
    const top = faceLayout({ type: 'pads' }, pads, 'face')!
    expect(top.map(p => p.n)).toEqual(['1', '2', '3'])
    expect(at(top, '1')).toEqual([0, 0]); expect(at(top, '3')).toEqual([1, 0]); expect(at(top, '2')).toEqual([0, 1])
    expect(at(faceLayout({ type: 'pads' }, pads, 'back')!, '1')).toEqual([1, 0])
  })
  it('only the pins the port has are drawn and set the pitch: a mounting pad numbered past them is left out', () => {
    const power = [{ n: '1', x: 0, y: 0 }, { n: '2', x: 635, y: 0 }, { n: '3', x: 1270, y: 0 }, { n: '4', x: 0, y: 635 }, { n: '7', x: 444, y: -600 }]
    const l = faceLayout({ type: 'pads' }, power, 'face', ['1', '2', '3', '4'])!
    expect(l.map(p => p.n)).toEqual(['1', '2', '3', '4'])
    expect(at(l, '3')).toEqual([2, 0]); expect(at(l, '4')).toEqual([0, 1])
  })
  it('a table-only connector has no drawing', () => {
    expect(faceLayout({ type: 'table', why: 'x' }, pads, 'face')).toBeNull()
  })
})

describe('labels', () => {
  it('always say which way the drawing is seen', () => {
    expect(viewLabel({ type: 'dsub', pins: 9, gender: 'male' }, 'face')).toBe('Looking into the port on the machine, wide row on top')
    expect(viewLabel({ type: 'dsub', pins: 9, gender: 'female' }, 'back')).toBe('From behind the socket (solder side), wide row on top')
    expect(viewLabel({ type: 'pads' }, 'face')).toBe('Seen from above the board (parts side)')
    expect(viewLabel({ type: 'pads' }, 'back')).toBe('Seen from below the board (solder side)')
  })
  it('say what the board has on each pin, never more', () => {
    expect(statusText('agree', 'TXD')).toBe('board: TXD')
    expect(statusText('noname', 'N$1')).toBe('board: unnamed net')
    expect(statusText('noname', 'N$1', 'R12 pin 2, U5 pin 14 +3 more')).toBe('board: unnamed net (R12 pin 2, U5 pin 14 +3 more)')
    expect(statusText('differ', 'TXD')).toBe('board: TXD, differs')
    expect(statusText('open', null)).toBe('board: no connection')
    expect(statusText('nopad', null)).toBe('board: no such pin')
    expect(statusText('nc', null)).toBe('not connected')
    expect(statusText('unknown', 'GND')).toBe('board: GND')
    expect(statusText('agree', '/Paula & Audio Stuff/up1')).toBe('board: up1')
    expect(netName('+5V')).toBe('+5V'); expect(netName('/a/b/~FIRE')).toBe('~FIRE')
  })
  it('name an unnamed net by the part pins it reaches wherever it is shown, never by its tool-made name', () => {
    expect(statusText('differ', 'Net-(CN13-2)', 'U5 pin 3, R22 pin 1')).toBe('board: unnamed net (U5 pin 3, R22 pin 1), differs')
    expect(statusText('differ', '/Sheet/N$12', 'U5 pin 3')).toBe('board: unnamed net (U5 pin 3), differs')
    expect(statusText('differ', 'Net-(CN13-2)')).toBe('board: unnamed net, differs')
    expect(statusText('differ', 'TXD', 'U5 pin 3')).toBe('board: TXD, differs')   // a named net keeps its name
    expect(statusText('unknown', 'Net-(CN900-31)', 'U1 pin 2')).toBe('board: unnamed net (U1 pin 2)')
    expect(boardNet('Net-(CN900-31)', 'U1 pin 2 +4 more')).toBe('unnamed net (U1 pin 2 +4 more)')
    expect(boardNet('unconnected-(CN1-Pad3)', 'only this pin')).toBe('unnamed net (only this pin)')
    expect(boardNet('/Paula & Audio Stuff/up1', 'U5 pin 3')).toBe('up1')
  })
  it('keep unknown and disputed pins exactly as they are', () => {
    expect(statusText('disputed', null, 'U5 pin 3')).toBe('board: unsure (netlist and copper disagree)')
    expect(statusText('unknown', null, 'U5 pin 3')).toBe('board: no connection')
  })
})

describe("the board's own schematic", () => {
  it('a pin whose netlist and copper disagree says so, never "no connection"', () => {
    expect(statusText('disputed', null)).toBe('board: unsure (netlist and copper disagree)')
  })
  it("shows the sheet's own name for a pin only where it is not the pin's name already", () => {
    expect(sheetName('+5V pull-up', '_AUTO')).toBe('sheet: _AUTO')
    expect(sheetName('_STROBE', '_STROBE')).toBeNull()
    expect(sheetName('FIRE*', 'FIRE')).toBe('sheet: FIRE')   // no active-low mark on the sheet: shown, as it is a different name
    expect(sheetName('GND', 'GROUND')).toBeNull()
    expect(sheetName('NC', 'sCD')).toBe('sheet: sCD')
    expect(sheetName('TXD', null)).toBeNull()
  })
  const port = (sheet: Port['sheet'], names: (string | null)[]) => ({ sheet, pins: names.map((x, i) => [String(i + 1), 'S', null, null, [], null, 'agree', null, x]) }) as unknown as Port
  it('says which schematic page the pin names come from, and when it is another revision', () => {
    expect(sheetLine(port({ page: 8, title: 'A600 Rev 2', same_revision: false }, ['_STROBE', null])))
      .toBe('Pin names from the A600 Rev 2 schematic (another revision), page 8.')
    expect(sheetLine(port({ page: 16, title: 'A4000 Rev B', same_revision: true }, ['FORWARD'])))
      .toBe('Pin names from the A4000 Rev B schematic, page 16.')
    expect(sheetLine(port({ page: 6, title: 'A1200 Rev 1', same_revision: false }, [null, null])))
      .toBe('The A1200 Rev 1 schematic (another revision), page 6, prints pin numbers only here.')
    expect(sheetLine(port(null, ['X']))).toBeNull()
  })
})
