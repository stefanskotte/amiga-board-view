import { describe, expect, it } from 'vitest'
import { DARK, THEMES } from './theme'
// @ts-expect-error the web app has no Node types; vitest runs under Node
import { readFileSync } from 'node:fs'

/** The board colours each theme sets in app.css, by name (--b-tin -> tin). */
function themes(): Record<string, Record<string, string>> {
  const css: string = readFileSync(new URL('./app.css', import.meta.url), 'utf8'), out: Record<string, Record<string, string>> = {}
  for (const m of css.matchAll(/\[data-theme=(\w+)\]\s*\{([^}]*)\}/g)) {
    out[m[1]] = Object.fromEntries([...m[2].matchAll(/--b-([\w-]+):\s*(#[0-9a-f]{6})/gi)].map(x => [x[1], x[2]]))
  }
  return out
}
/** WCAG contrast ratio of two #rrggbb colours. */
function contrast(a: string, b: string) {
  const lum = (h: string) => {
    const c = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255).map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
  }
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p)
  return (x + 0.05) / (y + 0.05)
}

/** How far apart two #rrggbb colours are, in RGB steps: tin is grey, the copper and mask coloured. */
function distance(a: string, b: string) {
  const c = (h: string) => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16))
  const [x, y] = [c(a), c(b)]
  return Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2])
}

describe('exposed metal colour', () => {
  const T = themes()
  it('every theme has a tin colour that stands out from the board, its copper and its solder mask', () => {
    for (const [id] of THEMES.filter(([t]) => t !== 'auto')) {
      const t = T[id]
      expect(t, id).toBeDefined()
      expect(t.tin, id).toMatch(/^#[0-9a-f]{6}$/i)
      expect(contrast(t.tin, t.bg), id).toBeGreaterThanOrEqual(3)
      for (const k of ['cu-top', 'cu-bot', 'mask']) expect(distance(t.tin, t[k]), `${id} ${k}`).toBeGreaterThanOrEqual(60)   // grey against coloured copper
    }
  })
  it('the built-in dark palette matches the dark theme', () => {
    expect(DARK.tin).toBe(T.dark.tin)
  })
})

/** The daisyUI colours each theme sets in app.css (--color-base-100 -> base-100). */
function ui(): Record<string, Record<string, string>> {
  const css: string = readFileSync(new URL('./app.css', import.meta.url), 'utf8'), out: Record<string, Record<string, string>> = {}
  for (const m of css.matchAll(/name: "(\w+)";([^}]*)\}/g)) out[m[1]] = Object.fromEntries([...m[2].matchAll(/--color-([\w-]+):\s*(#[0-9a-f]{6})/gi)].map(x => [x[1], x[2]]))
  return out
}
/** The muted (grey) text colour each theme sets in app.css. */
function dims(): Record<string, string> {
  const css: string = readFileSync(new URL('./app.css', import.meta.url), 'utf8')
  return Object.fromEntries([...css.matchAll(/\[data-theme=(\w+)\]\s*\{([^}]*)\}/g)].map(m => [m[1], /--dim:\s*(#[0-9a-f]{6})/i.exec(m[2])?.[1] ?? '']))
}

describe('muted text', () => {
  const U = ui(), D = dims()
  it('meets WCAG AA (4.5:1) on every background colour in every theme', () => {
    for (const [id] of THEMES.filter(([t]) => t !== 'auto')) {
      expect(D[id], id).toMatch(/^#[0-9a-f]{6}$/i)
      for (const bg of ['base-100', 'base-200', 'base-300']) expect(contrast(D[id], U[id][bg]), `${id} on ${bg}`).toBeGreaterThanOrEqual(4.5)
    }
  })
  it('meets WCAG AAA (7:1) on every background colour in the high-contrast theme', () => {
    for (const bg of ['base-100', 'base-200', 'base-300']) expect(contrast(D.contrast, U.contrast[bg]), bg).toBeGreaterThanOrEqual(7)
  })
  it('is set by the theme only, not mixed in the page', () => {
    const html: string = readFileSync(new URL('../index.html', import.meta.url), 'utf8')
    expect(/--dim\s*:/.test(html)).toBe(false)
  })
})
