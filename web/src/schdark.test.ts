import { describe, expect, it } from 'vitest'
import { SCH_DARK, schDark, setSchDark } from './schdark'

const mem = () => { const m = new Map<string, string>(); return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v) } } }

describe('dark schematic sheet', () => {
  it('is off until switched on, then remembered', () => {
    const s = mem()
    expect(schDark(s)).toBe(false); expect(schDark(null)).toBe(false)
    setSchDark(s, true); expect(schDark(s)).toBe(true)
    setSchDark(s, false); expect(schDark(s)).toBe(false)
  })
  it('inverts the sheet and turns the hues back, so red stays red and blue stays blue', () => {
    expect(SCH_DARK).toBe('invert(1) hue-rotate(180deg)')
  })
  it('a store that throws is no store', () => {
    const bad = { getItem: () => { throw new Error('no') }, setItem: () => { throw new Error('no') } }
    expect(schDark(bad)).toBe(false); expect(() => setSchDark(bad, true)).not.toThrow()
  })
})
