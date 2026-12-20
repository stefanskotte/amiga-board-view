import { describe, expect, it } from 'vitest'
import { NOTE_COLOURS, COLOURS, flagColours, nextColour } from './colour'
import { DARK, THEMES } from './theme'
import { STATUS } from './status'
// @ts-expect-error the web app has no Node types; vitest runs under Node
import { readFileSync } from 'node:fs'

/** The board background of each theme in app.css. */
function bgs(): Record<string, string> {
  const css: string = readFileSync(new URL('./app.css', import.meta.url), 'utf8'), out: Record<string, string> = {}
  for (const m of css.matchAll(/\[data-theme=(\w+)\]\s*\{([^}]*)\}/g)) { const b = /--b-bg:\s*(#[0-9a-f]{6})/i.exec(m[2]); if (b) out[m[1]] = b[1] }
  return out
}
function contrast(a: string, b: string) {
  const lum = (h: string) => {
    const c = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255).map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
  }
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p)
  return (x + 0.05) / (y + 0.05)
}

describe('note colours', () => {
  it('are White, Red, Green and Yellow, in that order', () => {
    expect(COLOURS).toEqual(['white', 'red', 'green', 'yellow'])
    expect(COLOURS.map(c => NOTE_COLOURS[c].word)).toEqual(['White', 'Red', 'Green', 'Yellow'])
  })
  it('the label on each colour reads at 4.5:1 or better', () => {
    for (const c of COLOURS) expect(contrast(NOTE_COLOURS[c].ink, NOTE_COLOURS[c].fill), c).toBeGreaterThanOrEqual(4.5)
  })
  it('each flag stands out from the board in every theme (its fill or its edge at 3:1 or better)', () => {
    const B = bgs()
    for (const [id] of THEMES.filter(([t]) => t !== 'auto')) {
      expect(B[id], id).toBeDefined()
      for (const c of COLOURS) {
        const d = NOTE_COLOURS[c]
        expect(Math.max(contrast(d.fill, B[id]), contrast(d.edge, B[id])), `${id} ${c}`).toBeGreaterThanOrEqual(3)
      }
    }
  })
  it('a red note is not the Bad status red, nor a green note the OK green', () => {
    expect(NOTE_COLOURS.red.fill.toLowerCase()).not.toBe(STATUS.bad.colour)
    expect(NOTE_COLOURS.green.fill.toLowerCase()).not.toBe(STATUS.ok.colour)
  })
  it('picking the chosen colour again clears it; another changes it', () => {
    expect(nextColour(undefined, 'red')).toBe('red')
    expect(nextColour('red', 'red')).toBeUndefined()
    expect(nextColour('red', 'green')).toBe('green')
  })
  it('a note with no colour keeps the theme note colour; one with a colour uses it', () => {
    expect(flagColours(undefined, DARK)).toEqual({ fill: DARK.note, ink: DARK.noteInk, edge: DARK.halo })
    expect(flagColours('yellow', DARK)).toEqual(NOTE_COLOURS.yellow)
  })
})
