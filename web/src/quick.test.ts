import { describe, expect, it } from 'vitest'
import { fixture } from './fixture'
import { buildModel } from './model'
import { LONG_PRESS_MS, anchorOf, cardTitle, dropLabel, flagLabel, nearest, typesText, wasTap } from './quick'

const m = buildModel(fixture), U1 = m.parts.find(p => p.ref === 'U1')!, pin2 = U1.pads[1]

describe('quick note targets', () => {
  it('a pin under the pointer is the pin; Shift takes its part, Alt a board spot', () => {
    expect(anchorOf({ pad: pin2, part: null, spot: [1401, 1002] }, {})).toEqual({ kind: 'pin', part: 'U1', pin: '2' })
    expect(anchorOf({ pad: pin2, part: null, spot: [1401, 1002] }, { shift: true })).toEqual({ kind: 'part', part: 'U1' })
    expect(anchorOf({ pad: pin2, part: null, spot: [1401, 1002] }, { alt: true })).toEqual({ kind: 'board', x: 1401, y: 1002 })
  })
  it('a part body is the part, anything else a board spot, nothing at all is nothing', () => {
    expect(anchorOf({ pad: null, part: U1, spot: [1200, 950] }, {})).toEqual({ kind: 'part', part: 'U1' })
    expect(anchorOf({ pad: null, part: null, spot: [2500.4, 2000.6] }, {})).toEqual({ kind: 'board', x: 2500, y: 2001 })
    expect(anchorOf({ pad: null, part: null, spot: null }, {})).toBeNull()
  })
  it('the card says what the note is attached to', () => {
    expect(cardTitle({ kind: 'pin', part: 'U1', pin: '2' }, m)).toEqual(['Note on U1 pin 2', 'B2'])
    expect(cardTitle({ kind: 'pin', part: 'R5', pin: '2' }, m)).toEqual(['Note on R5 pin 2', 'no known connection'])
    expect(cardTitle({ kind: 'part', part: 'U1' }, m)).toEqual(['Note on U1', '74F74'])
    expect(cardTitle({ kind: 'board', x: 3100, y: 3100 }, m)).toEqual(['Note on a board spot', 'near R5'])
  })
  it('while dragging, a label says where the note will go', () => {
    expect(dropLabel({ kind: 'pin', part: 'U1', pin: '3' }, m)).toBe('→ U1 pin 3')
    expect(dropLabel({ kind: 'part', part: 'R5' }, m)).toBe('→ R5')
    expect(dropLabel({ kind: 'board', x: 1, y: 1 }, m)).toBe('→ board spot')
  })
  it('a flag shows the pin number, the part, or the first words of a spot note', () => {
    expect(flagLabel({ id: 'a', at: { kind: 'pin', part: 'U1', pin: '2' }, text: 'x', t: 0 })).toBe('2')
    expect(flagLabel({ id: 'a', at: { kind: 'part', part: 'U1' }, text: 'x', t: 0 })).toBe('U1')
    expect(flagLabel({ id: 'a', at: { kind: 'board', x: 0, y: 0 }, text: 'Corrosion from battery leak\nsecond', t: 0 })).toBe('Corrosion from bat…')
    expect(flagLabel({ id: 'a', at: { kind: 'board', x: 0, y: 0 }, text: '', t: 0 })).toBe('')
  })
  it('the nearest part to a spot is by distance to its box', () => {
    expect(nearest(m, 1000, 1200)?.ref).toBe('U1')
    expect(nearest(m, 4000, 600)?.ref).toBe('CU1')
  })
})

describe('typesText', () => {
  it('text fields, text areas and lists take the keys', () => {
    expect(typesText('TEXTAREA')).toBe(true)
    expect(typesText('SELECT')).toBe(true)
    expect(typesText('INPUT', 'text')).toBe(true)
    expect(typesText('INPUT', 'search')).toBe(true)
    expect(typesText('INPUT', 'number')).toBe(true)
  })
  it('a switch, a box or a button just clicked does not: N and 1 2 3 still work', () => {
    expect(typesText('INPUT', 'checkbox')).toBe(false)
    expect(typesText('INPUT', 'radio')).toBe(false)
    expect(typesText('BUTTON')).toBe(false)
    expect(typesText('CANVAS')).toBe(false)
  })
  it('a slider keeps its arrow keys only when asked', () => {
    expect(typesText('INPUT', 'range')).toBe(false)
    expect(typesText('INPUT', 'range', true)).toBe(true)
  })
})

describe("wasTap: the touch's own times decide a long-press, not when the page got to handle them", () => {
  it('a finger lifted before half a second is a tap, however late its lift is handled', () => {
    expect(LONG_PRESS_MS).toBe(500)
    expect(wasTap(1000, 1080)).toBe(true)
    expect(wasTap(1000, 1499)).toBe(true)
  })
  it('held for half a second or more it is a long-press', () => {
    expect(wasTap(1000, 1500)).toBe(false)
    expect(wasTap(1000, 1700)).toBe(false)
  })
})
