import { samePcb, withPcb, type PcbColours } from './pcb'

/** The viewer's themes. Each is a daisyUI theme for the controls plus --b-* colours for the board drawing (app.css), so the
 *  board, the schematic pane and 3D follow the theme. "auto" follows the system's light or dark setting. */
export const THEMES = [
  ['auto', 'Match system'], ['dark', 'Dark'], ['light', 'Light'], ['slate', 'Slate'], ['contrast', 'High contrast'], ['greenboard', 'Green board'],
] as const
export type ThemeId = typeof THEMES[number][0]
const KEY = 'abv-theme'

/** Colours the canvas drawings use. */
export interface Palette {
  bg: string; edge: string; copper: [string, string, string, string]; padTop: string; padBot: string; padTh: string; via: string
  silk: string; text: string; halo: string; pin: string; star: string; hot: string; mask: string; tin: string
  /** The colour the board is filled with ('' draws no fill), and of the marks on it (the pin pointed at, the part flashed). */
  board: string; mark: string
  note: string; noteInk: string; noteOther: string; sch: string; sel: string[]
}
/** The dark theme's colours: used before the page's styles are read, and in tests. */
export const DARK: Palette = {
  bg: '#111418', edge: '#6b778a', copper: ['#b5633f', '#4470b8', '#7d6a3a', '#5d7a4a'], padTop: '#e6b08f', padBot: '#9dbbec', padTh: '#c9ced6',
  via: '#8b93a1', silk: '#e9ecf1', text: '#ffffff', halo: '#0b0d10', pin: '#14171c', star: '#ffffff', hot: '#5b9cf5', mask: '#2f4a36', tin: '#9fb0bf', board: '', mark: '#ffffff',
  note: '#ffffff', noteInk: '#111418', noteOther: '#9aa5b5', sch: '#2a2f37',
  sel: ['#ffe14d', '#4dffb8', '#ff6fcf', '#62d0ff', '#ff9a3d', '#b69cff', '#a8f03c', '#ff6b6b'],
}
export let pal: Palette = DARK
/** The theme's own colours, without the project's board colours: the start page's preview draws with these. */
export let base: Palette = DARK
let pcb: PcbColours | undefined
/** Draw with this palette. For the 3D view: it is a script of its own (vite.3d.config.ts) with its own copy of this file,
 *  so the app hands it the palette in use. */
export const setPalette = (p: Palette) => { pal = p }

/** Read the board colours of the theme now on the page. */
export function readPalette(root: Element = document.documentElement): Palette {
  const cs = getComputedStyle(root), g = (k: string, d: string) => cs.getPropertyValue('--b-' + k).trim() || d
  const sel = g('sel', '').split(',').map(s => s.trim()).filter(Boolean)
  return {
    bg: g('bg', DARK.bg), edge: g('edge', DARK.edge), copper: [g('cu-top', DARK.copper[0]), g('cu-bot', DARK.copper[1]), g('cu-in1', DARK.copper[2]), g('cu-in2', DARK.copper[3])],
    padTop: g('pad-top', DARK.padTop), padBot: g('pad-bot', DARK.padBot), padTh: g('pad-th', DARK.padTh), via: g('via', DARK.via), silk: g('silk', DARK.silk),
    text: g('text', DARK.text), halo: g('halo', DARK.halo), pin: g('pin', DARK.pin), star: g('star', DARK.star), hot: g('hot', DARK.hot), mask: g('mask', DARK.mask), tin: g('tin', DARK.tin), board: '', mark: g('text', DARK.text),
    note: g('note', DARK.note), noteInk: g('note-ink', DARK.noteInk), noteOther: g('note-other', DARK.noteOther), sch: g('sch', DARK.sch),
    sel: sel.length === DARK.sel.length ? sel : DARK.sel,
  }
}

const dark = () => matchMedia('(prefers-color-scheme: dark)').matches
/** The theme picked in this browser, or "auto". */
export function chosen(): ThemeId {
  try { const t = localStorage.getItem(KEY); if (THEMES.some(([id]) => id === t)) return t as ThemeId } catch { /* private mode */ }
  return 'auto'
}
/** The theme to draw with: the picked one, or light or dark from the system. */
export const resolve = (t: ThemeId) => t === 'auto' ? (dark() ? 'dark' : 'light') : t

/** Put a theme on the page, remember the choice, and tell the drawings (onChange gets the old and new palette). */
export function applyTheme(t: ThemeId, onChange: (old: Palette, now: Palette) => void, keep = true) {
  document.documentElement.dataset.theme = resolve(t)
  if (keep) try { t === 'auto' ? localStorage.removeItem(KEY) : localStorage.setItem(KEY, t) } catch { /* not kept */ }
  const old = pal; base = readPalette(); pal = pcb ? withPcb(base, pcb) : base; onChange(old, pal)
}
/** Draw the board in a project's colours, or in the theme's (none given). onChange only when something changed. */
export function applyPcb(c: PcbColours | undefined, onChange: (old: Palette, now: Palette) => void) {
  if (samePcb(c, pcb)) return
  const old = pal; pcb = c; pal = c ? withPcb(base, c) : base; onChange(old, pal)
}
/** Follow the system's setting while the choice is "auto". */
export function watchSystem(onChange: (old: Palette, now: Palette) => void) {
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { if (chosen() === 'auto') applyTheme('auto', onChange, false) })
}
/** A signal colour in the new palette at the same place as in the old one. */
export const recolour = (c: string, old: Palette, now: Palette) => { const i = old.sel.indexOf(c); return i >= 0 ? now.sel[i] : c }
