/* Note colours (owner, 20 December 2026: "could we just add a color WHITE, RED, GREEN, YELLOW swatch that you could click
   on in edit mode?"). A note with no colour keeps the theme's note colour. The colours are the same in every theme: a red
   note is red everywhere. Each has a label colour that reads at 4.5:1 or better on it and an edge that keeps it apart from
   a light board (colour.test.ts). They are lighter than the status signs (OK, Bad, Check), which keep their own shapes. */
import type { Palette } from './theme'

export type Colour = 'white' | 'red' | 'green' | 'yellow'
export interface Swatch { word: string; fill: string; ink: string; edge: string }

export const NOTE_COLOURS: Record<Colour, Swatch> = {
  white: { word: 'White', fill: '#ffffff', ink: '#111418', edge: '#5b6270' },
  red: { word: 'Red', fill: '#ef5350', ink: '#111418', edge: '#8e1b1b' },
  green: { word: 'Green', fill: '#66bb6a', ink: '#111418', edge: '#1b5e20' },
  yellow: { word: 'Yellow', fill: '#ffd54f', ink: '#111418', edge: '#7a5a00' },
}
export const COLOURS = Object.keys(NOTE_COLOURS) as Colour[]
export const isColour = (v: unknown): v is Colour => typeof v === 'string' && (COLOURS as string[]).includes(v)

/** The colour picked again clears it; another one changes it. */
export function nextColour(cur: Colour | undefined, pick: Colour): Colour | undefined { return cur === pick ? undefined : pick }

/** What a note flag is drawn in: its colour, or the theme's note colour when it has none. */
export function flagColours(c: Colour | undefined, p: Palette): Omit<Swatch, 'word'> {
  return c ? NOTE_COLOURS[c] : { fill: p.note, ink: p.noteInk, edge: p.halo }
}
