/** The board's own colours: solder mask, tracks, pads and silkscreen, picked per project ("add some pcb colors, as with
 *  themes - make them customizable and saving to the project abv file", Stefan, 22 December 2026). They replace the
 *  theme's board colours in 2D, 3D and the minimap; the controls and the schematic keep the theme's. */
import { DARK, type Palette } from './theme'

export interface PcbColours { board: string; top: string; bottom: string; pads: string; silk: string }
/** The five colours, with the label of each in the menu. */
export const PCB_PARTS = [['board', 'Board'], ['top', 'Top tracks'], ['bottom', 'Bottom tracks'], ['pads', 'Pads'], ['silk', 'Silkscreen']] as const
/** Ready-made boards. The tracks stand out more than under a real solder mask: following them is what the view is for. */
export const PCBS: readonly [id: string, name: string, c: PcbColours][] = [
  ['green', 'Green', { board: '#14472a', top: '#6fbf73', bottom: '#4fa5a8', pads: '#e2c878', silk: '#f4f4ee' }],
  ['blue', 'Blue', { board: '#12305f', top: '#6fa3e8', bottom: '#9a86dc', pads: '#e2c878', silk: '#f4f6fa' }],
  ['red', 'Red', { board: '#6b1318', top: '#e58474', bottom: '#c98bb0', pads: '#ead08a', silk: '#fbf4f2' }],
  ['purple', 'Purple', { board: '#3b1a5c', top: '#b088e0', bottom: '#7f94e0', pads: '#e8cb7c', silk: '#f7f3fb' }],
  ['black', 'Black', { board: '#17181b', top: '#9a8f7d', bottom: '#6f86a3', pads: '#e2c878', silk: '#f2f2f2' }],
  ['white', 'White', { board: '#eceae4', top: '#a5764a', bottom: '#5f83ad', pads: '#8a6d1f', silk: '#1d1f22' }],
  ['yellow', 'Yellow', { board: '#d9b23a', top: '#8a5a12', bottom: '#4f6f2a', pads: '#5b5f66', silk: '#1f1a0c' }],
]

const HEX = /^#[0-9a-f]{6}$/i
/** Colours from a file or from storage: all five as #rrggbb, or none. */
export function readPcb(v: unknown): PcbColours | undefined {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return undefined
  const o = v as Record<string, unknown>, c = {} as PcbColours
  for (const [k] of PCB_PARTS) { const x = o[k]; if (typeof x !== 'string' || !HEX.test(x)) return undefined; c[k] = x.toLowerCase() }
  return c
}
export const samePcb = (a?: PcbColours, b?: PcbColours) => a === b || (!!a && !!b && PCB_PARTS.every(([k]) => a[k] === b[k]))
/** Which ready-made board these colours are; 'own' when they were changed, '' for the theme's. */
export const pcbId = (c?: PcbColours) => !c ? '' : PCBS.find(([, , x]) => samePcb(x, c))?.[0] ?? 'own'
/** The theme's colours as a start for changing one. */
export const fromTheme = (p: Palette): PcbColours => ({ board: p.mask, top: p.copper[0], bottom: p.copper[1], pads: p.padTh, silk: p.silk })

type RGB = [number, number, number]
const rgb = (h: string): RGB => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)) as RGB
/** a with share t of b in it. */
export function mix(a: string, b: string, t: number) { const x = rgb(a), y = rgb(b); return '#' + x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, '0')).join('') }
/** WCAG contrast ratio of two #rrggbb colours. */
export function contrast(a: string, b: string) {
  const lum = (h: string) => { const c = rgb(h).map(v => (v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2] }
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p)
  return (x + 0.05) / (y + 0.05)
}
/** c, moved towards white or black by as little as gives it `min` contrast on every one of `on` (or the most there is). */
export function seen(c: string, on: string[], min: number) {
  const worst = (x: string) => Math.min(...on.map(b => contrast(x, b)))
  let best = c, most = worst(c)
  for (let t = 0; t <= 1.0001; t += 0.05) for (const to of ['#ffffff', '#000000']) {
    const x = mix(c, to, Math.min(t, 1)), w = worst(x)
    if (w >= min) return x
    if (w > most) { best = x; most = w }
  }
  return best
}
/** Signal colours for a light board, where the themes' bright ones would have to be darkened until they looked alike. */
export const INK = ['#0a3fd6', '#a30000', '#006b2d', '#8a00b8', '#6b3a00', '#00616e', '#c2006b', '#101010']
/** How far apart (RGB distance) the two most alike of these colours are. */
export function apart(cs: string[]) {
  let m = Infinity
  cs.forEach((a, i) => { for (const b of cs.slice(i + 1)) { const x = rgb(a), y = rgb(b); m = Math.min(m, Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2])) } })
  return m
}
/** The palette with the board in these colours. Followed signals, connection lines and marks keep the theme's colours
 *  where they show on this board, and are made lighter or darker where they would not. */
export function withPcb(p: Palette, c: PcbColours): Palette {
  const on = [c.board, mix(c.board, c.top, 0.36), mix(c.board, c.bottom, 0.36)]   // tracks are this faint while a signal is followed
  const s = (x: string) => seen(x, on, 3)
  // the theme's signal colours when they stay easy to tell apart on this board, else the set that does best
  const sets = [p.sel, DARK.sel, INK].map(x => x.map(s)), sel = sets.find(x => apart(x) >= 45) ?? sets.reduce((a, b) => apart(b) > apart(a) ? b : a)
  return { ...p, board: c.board, mask: c.board, copper: [c.top, c.bottom, seen(p.copper[2], [c.board], 1.8), seen(p.copper[3], [c.board], 1.8)],
    padTop: c.pads, padBot: c.pads, padTh: c.pads, via: mix(c.pads, c.board, 0.3), tin: c.pads, silk: c.silk,
    pin: contrast('#ffffff', c.pads) > contrast('#000000', c.pads) ? '#ffffff' : '#000000', star: s(p.star), hot: s(p.hot), mark: s(p.mark), sel }
}
/** How strongly the sheets of the 3D stack-up are tinted with a chosen board colour: faint, as up to four lie over each other. */
export const SHEET = 0.03
/** c with another HSL lightness: it stays the same red or blue, where mixing in white would wash it out. */
function lit(c: string, l: number) {
  const [r, g, b] = rgb(c).map(v => v / 255), hi = Math.max(r, g, b), lo = Math.min(r, g, b), l0 = (hi + lo) / 2, d = hi - lo
  const sat = d ? d / (1 - Math.abs(2 * l0 - 1)) : 0, k = (1 - Math.abs(2 * l - 1)) * sat
  return '#' + [r, g, b].map(v => Math.round(255 * (l + (d ? ((v - lo) / d - 0.5) * k : 0))).toString(16).padStart(2, '0')).join('')
}
/** A colour on those see-through sheets: the background shows through them, so that is what it has to show against. */
export function onSheet(c: string, p: Palette, min = 3) {
  if (!p.board) return c
  const on = [p.bg, mix(p.bg, p.board, 0.3)], ok = (x: string) => on.every(b => contrast(x, b) >= min)
  if (ok(c)) return c
  const [hi, lo] = [Math.max(...rgb(c)), Math.min(...rgb(c))], l0 = (hi + lo) / 510
  for (let d = 0.02; d < 1; d += 0.02) for (const l of [l0 + d, l0 - d]) if (l > 0 && l < 1) { const x = lit(c, l); if (ok(x)) return x }
  return seen(c, on, min)
}
