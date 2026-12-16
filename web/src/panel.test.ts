import { describe, expect, it } from 'vitest'
import { cleanValue, generated, kindOf } from './panel'
import { recolour, type Palette } from './theme'

describe('part values', () => {
  it('drops catalogue prefixes so the chip name comes first', () => {
    expect(cleanValue('IC, SM, LSI, CIA 8520A-1')).toBe('CIA 8520A-1')
    expect(cleanValue('IC, PAULA 8364R7')).toBe('PAULA 8364R7')
  })
  it('keeps a value that is only a prefix-like word', () => {
    expect(cleanValue('IC')).toBe('IC')
    expect(cleanValue('10K')).toBe('10K')
  })
})

describe('generated signal names', () => {
  it('marks names a tool made up', () => {
    expect(generated('N$123')).toBe(true)
    expect(generated('Net-(U8-Pad1)')).toBe(true)
    expect(generated('_CPURESET')).toBe(false)
  })
})

describe('part kinds', () => {
  it('groups chips, connectors and the rest', () => {
    expect(kindOf('U400')).toBe(0)
    expect(kindOf('CN11')).toBe(1)
    expect(kindOf('J3')).toBe(1)
    expect(kindOf('R400')).toBe(2)
    expect(kindOf('C12')).toBe(2)
  })
})

describe('theme change', () => {
  it('keeps each followed signal at the same place in the new palette', () => {
    const a = { sel: ['#a', '#b', '#c'] } as Palette, b = { sel: ['#x', '#y', '#z'] } as Palette
    expect(recolour('#b', a, b)).toBe('#y')
    expect(recolour('#q', a, b)).toBe('#q')
  })
})
