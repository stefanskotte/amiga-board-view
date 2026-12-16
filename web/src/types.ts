/** Board data as written by tools/export_data.py. Coordinates are integers in 0.01 mm, y down. */
export type Pad = [pin: string, x: number, y: number, w: number, h: number, angle: number, shape: 0 | 1, layer: 0 | 1 | 2, net: number]
/** Body for the 3D view: corners c0, c1, c2 of a box (c3 = c0 + c2 - c1), its height (all 0.01 mm) and a class.
 *  The height is always an estimate (tools/heights.py); 0 means nothing stands on the board. */
export type Body = [x0: number, y0: number, x1: number, y1: number, x2: number, y2: number, height: number, cls: string]
export type Part = [ref: string, value: string, side: 0 | 1, pads: Pad[], outlines: number[][], body?: Body]
/** Per net: [net, top, bottom, inner1, inner2], each layer a flat list of x1,y1,x2,y2,width. */
export type Track = [number, number[], number[], number[], number[]]
export type Via = [x: number, y: number, diameter: number, net: number]
export type Poly = [layer: number, net: number, points: number[]]

export interface BoardData {
  format: 1
  id: string
  nets: string[]
  tracks: Track[]
  vias: Via[]
  polys: Poly[]
  parts: Part[]
  /** Power and ground nets, named by hand in board.yaml. Missing in older files. */
  power?: number[]
  outline: number[][]
}

export interface BoardMeta {
  id: string
  name: string
  kind: string
  credit: string
  licence: string
  licence_url: string
  source_url: string
  schematic_url: string | null
  note: string | null
  bytes: number
  /** The schematic set this board is linked to, from board.yaml. */
  schematic?: { set: string; same_revision: boolean; note?: string } | null
}

/** Present only in the offline file: every board embedded, so nothing is fetched. */
export interface Embedded { index: BoardMeta[]; boards: Record<string, BoardData> }
declare global { var ABV_DATA: Embedded | undefined }
