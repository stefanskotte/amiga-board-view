import type { BoardData, Body, Via } from './types'

export type Box = [number, number, number, number]
export interface PadM { part: PartM; n: string; x: number; y: number; w: number; h: number; a: number; round: boolean; L: 0 | 1 | 2; net: number }
export interface PartM { ref: string; val: string; side: 0 | 1; bb: Box; pads: PadM[]; th: boolean; outlines: number[][]; body?: Body }
export interface NetM { pins: PadM[]; vias: Via[] }
/** pin: what a pad is called on this board. 'pad' when the source has no pin numbers and pads are numbered in file order. */
export interface Model { data: BoardData; parts: PartM[]; nets: NetM[]; grid: Map<string, PadM[]>; box: Box; pin: 'pin' | 'pad' }

const cap = (s: string) => s[0].toUpperCase() + s.slice(1)
export const pinLabel = (m: Model, n: string) => cap(m.pin) + ' ' + n
export const pinCount = (m: Model, k: number) => k + ' ' + m.pin + (k === 1 ? '' : 's')
export const pinsTitle = (m: Model) => cap(m.pin) + 's'
/** The switch label and the phrase for the nets the star view leaves out: power and ground named by hand, or on a
 *  copper-only board the nets that fill an inner plane layer (nothing there is named, so nothing is called ground). */
export const powerWords = (m: Model): [string, string] => m.data.copper_only ? ['Include inner-plane nets', 'on inner-plane nets'] : ['Include power and ground', 'power or ground']
/** Said once on a part of a board whose pads are numbered in file order. */
export const FILE_ORDER = 'This board\'s layout file has no pin numbers: pads are numbered in the order the file lists them, not by pin.'
/** The banner on a board whose connections come only from its copper. */
/** The same, short enough for one line on a phone. */
export const COPPER_SHORT = 'Copper only: a missing line is not proof of no connection.'
export const COPPER_ONLY = 'Connections come from the copper in this board\'s Gerbers. A missing line is not proof that there is no connection.'

export const BUCKET = 500
export const key = (i: number, j: number) => i + ',' + j

/** Index a board for drawing, clicking and searching. Pure: no DOM. */
export function buildModel(data: BoardData): Model {
  const nets: NetM[] = data.nets.map(() => ({ pins: [], vias: [] }))
  const grid = new Map<string, PadM[]>()
  const box: Box = [1e9, 1e9, -1e9, -1e9]
  const grow = (b: Box, x: number, y: number) => { b[0] = Math.min(b[0], x); b[1] = Math.min(b[1], y); b[2] = Math.max(b[2], x); b[3] = Math.max(b[3], y) }
  for (const v of data.vias) if (v[3] >= 0) nets[v[3]].vias.push(v)
  const parts = data.parts.map(([ref, val, side, pads, outlines, body]) => {
    const o: PartM = { ref, val, side, bb: [1e9, 1e9, -1e9, -1e9], pads: [], th: false, outlines, body }
    o.pads = pads.map(([n, x, y, w, h, a, c, L, net]) => {
      const d: PadM = { part: o, n, x, y, w, h, a, round: !!c, L, net }
      const r = -a * Math.PI / 180, C = Math.abs(Math.cos(r)), S = Math.abs(Math.sin(r))
      const ex = C * w / 2 + S * h / 2, ey = S * w / 2 + C * h / 2
      grow(o.bb, x - ex, y - ey); grow(o.bb, x + ex, y + ey)
      if (net >= 0) nets[net].pins.push(d)
      for (let i = Math.floor((x - ex) / BUCKET); i <= Math.floor((x + ex) / BUCKET); i++)
        for (let j = Math.floor((y - ey) / BUCKET); j <= Math.floor((y + ey) / BUCKET); j++) {
          const k = key(i, j), g = grid.get(k)
          g ? g.push(d) : grid.set(k, [d])
        }
      return d
    })
    o.th = o.pads.some(d => d.L === 2)
    grow(box, o.bb[0], o.bb[1]); grow(box, o.bb[2], o.bb[3])
    return o
  })
  for (const a of data.outline) for (let i = 0; i < a.length; i += 2) grow(box, a[i], a[i + 1])
  return { data, parts, nets, grid, box, pin: data.pin_names === 'file-order' ? 'pad' : 'pin' }
}
