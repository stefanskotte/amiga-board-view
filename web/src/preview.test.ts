import { describe, expect, it } from 'vitest'
import { absolute, caption, counts, fit, labelFor, lines, unpack, type Preview, type Trace } from './preview'

describe('unpack', () => {
  it('reads the numbers tools/preview.py packs', () => {
    // pack_int over these in tools/preview.py gives this string (tests/test_preview.py checks the other way)
    expect(unpack('012UVW1X1m-1l-1Wan7')).toEqual([0, -1, 1, 15, -16, 16, -17, 1000, -1000, 123456])
    expect(() => unpack('0"')).toThrow()
  })
})

describe('lines', () => {
  it('turns packed polylines into absolute points, each line starting from the last one', () => {
    // two lines: (3,4)->(5,4)->(5,10), then (0,0)->(100,-3) given as a step of (-3,-4) from (3,4)
    const enc = (ns: number[]) => ns.map(n => { let z = n >= 0 ? 2 * n : -2 * n - 1, s = ''; const A = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_'; while (z >= 32) { s += A[32 + (z & 31)]; z >>= 5 } return s + A[z] }).join('')
    expect(lines(enc([3, 3, 4, 2, 0, 0, 6, 2, -3, -4, 100, -3]))).toEqual([[3, 4, 5, 4, 5, 10], [0, 0, 100, -3]])
    expect(lines('')).toEqual([])
  })
})

describe('absolute', () => {
  it('adds up steps, optionally after a leading value', () => {
    expect(absolute([10, 20, 5, 0, 0, -3])).toEqual([10, 20, 15, 20, 15, 17])
    expect(absolute([42, 1, 1, 2, 2], 1)).toEqual([1, 1, 3, 3])
  })
})

describe('fit', () => {
  it('centres the drawing in the box with a margin, keeping its shape', () => {
    const f = fit(480, 240, 500, 340, 10)
    expect(f.k).toBeCloseTo(480 / 480)
    expect(f.ox).toBeCloseTo(10); expect(f.oy).toBeCloseTo((340 - 240) / 2)
    const g = fit(480, 480, 460, 300, 10)   // a square board in a wide box: the height decides
    expect(g.k).toBeCloseTo(280 / 480); expect(g.ox).toBeCloseTo((460 - 280) / 2); expect(g.oy).toBeCloseTo(10)
  })
})

const tr: Trace = { net: '-RST', ref: 'U1', pin: '18', word: 'pin', more: 6, start: [1, 2], pads: [], route: [] }
describe('caption and label', () => {
  it('says what is traced, from where, to how many pads', () => {
    expect(caption(tr)).toBe('Tracing -RST: from U1 pin 18 to 6 more pads.')
    expect(caption({ ...tr, word: 'pad', more: 1 })).toBe('Tracing -RST: from U1 pad 18 to 1 more pad.')
  })
  it('names the board and the signal for a screen reader', () => {
    const p = { parts: 445, nets: 1, trace: tr } as Preview
    expect(labelFor('A500 Rev 8A', p)).toBe("A500 Rev 8A: drawing of the board's copper, tracing the signal -RST from U1 pin 18 to 6 more pads")
    expect(labelFor('A500 Rev 8A', null)).toBe('A500 Rev 8A: drawing of the board')
    expect(counts(p)).toBe('445 parts · 1 net')
  })
})
