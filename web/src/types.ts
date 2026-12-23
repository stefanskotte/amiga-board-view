/** Board data as written by tools/export_data.py. Coordinates are integers in 0.01 mm, y down. */
export type Pad = [pin: string, x: number, y: number, w: number, h: number, angle: number, shape: 0 | 1, layer: 0 | 1 | 2, net: number]
/** Body for the 3D view: corners c0, c1, c2 of a box (c3 = c0 + c2 - c1), its height (all 0.01 mm) and a class.
 *  The height is always an estimate (tools/heights.py); 0 means nothing stands on the board. */
export type Body = [x0: number, y0: number, x1: number, y1: number, x2: number, y2: number, height: number, cls: string, kind?: string, out?: [number, number]]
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
  /** Port pinouts from pinouts/*.yaml and boards/<id>/pinouts.yaml, each pin checked against this board's net. */
  pinouts?: Pinouts
  /** What the pins of the chips do, for the parts tools/chips.py could prove on this board. */
  chips?: Chips
  /** Power and ground nets, named by hand in board.yaml. Missing in older files. */
  power?: number[]
  /** Signals this board's data cannot be right about, named by hand in board.yaml with the reason: they get no expected voltage. */
  no_volts?: number[]
  outline: number[][]
  /** Silkscreen no part claims, as printed (board markings, pin-1 marks): [side, x, y, x, y, ...]. Chris's boards. */
  silk?: number[][]
  /** The printed silkscreen from the board's Gerbers, top and bottom: [pol, w, x0, y0, ...] items (see src/silk.ts). */
  silkscreen?: [number[][], number[][]]
  /** Exposed metal, top and bottom: the solder mask openings of the board's Gerbers that are not just a pad's, as
   *  [pol, w, x0, y0, dx1, dy1, ...] items like the silkscreen (tools/silk.py openings). Drawing only, never a connection. */
  exposed?: [number[][], number[][]]
  /** Pins whose netlist name their copper contradicts: [ref, pin, netlist name, the copper's net or -1]. Chris's boards. */
  disputed?: Dispute[]
  /** Disputed pins the schematic settled, now on their net: [ref, pin, page (0-based), x, y], x and y the pin stub's outer end in PDF points, y down. */
  from_sheet?: [string, string, number, number, number][]
  /** The board's linked schematic is of its own revision, so a sheet name is the design, not a suggestion. */
  sheet_same_revision?: boolean
  /** 'file-order': the source has no pin numbers, so pads are numbered in the order its file lists them (Sprint-Layout). */
  pin_names?: 'file-order'
  /** Connections come only from touching copper in the board's Gerbers: a missing line is not proof of no connection. */
  copper_only?: boolean
  /** On a copper-only board: the nets filling an inner plane layer, left out of the star view by default. */
  plane_nets?: number[]
  /** 3D models in place of parts' boxes (models/boards/*.yaml): [ref, model, x, y, angle in degrees, lift]. */
  models?: [string, string, number, number, number, number][]
  /** Display names for tool-named nets (boards/<id>/net_names.yaml): [net, name, where the name comes from]. */
  net_names?: [number, string, string][]
  /** What the schematic suggests for tool-named nets (net_names.suggested.yaml): [net, name, page (0-based), x, y]. Never shown as the name. */
  suggest?: [number, string, number, number, number][]
  /** The schematic those come from is of this board's own revision. */
  suggest_same_revision?: boolean
  /** Friendly names for chips and connectors (boards/<id>/part_names.yaml): [ref, name, where it comes from]. */
  part_names?: [string, string, string][]
  /** Part values this project added where the source data has none (boards/<id>/values.yaml), already set in parts:
   *  [ref, where the value comes from, how it was checked]. */
  added_values?: [string, string, string][]
  /** How resistor packs are wired inside (boards/<id>/packs.yaml): [ref, wiring, where that comes from]. Only adjacent
   *  (1-2, 3-4 ...) and opposite (i to N + 1 - i) packs pass a signal; any pack not listed is not known. */
  packs?: [string, 'adjacent' | 'opposite' | 'bussed' | 'terminator' | 'unfitted', string][]
  /** The meshes those name, added when the board is loaded (data/models.json). */
  meshes?: Record<string, MeshData>
}

/** A 3D model (models/mesh/*.json): centred on its pins, z up from the board's surface, 0.01 mm int16, by colour. */
export interface MeshData { bb: number[]; pins: number[]; groups: { c: number[]; p: string; i: string; i32?: boolean }[] }

export interface BoardMeta {
  id: string
  name: string
  kind: string
  credit: string
  licence: string
  licence_url: string
  source_url: string
  schematic_url: string | null
  /** Where the printed silkscreen comes from, when the board has one. */
  silkscreen?: string | null
  /** Where the exposed metal (solder mask openings) comes from, when the board has it. */
  exposed?: string | null
  note: string | null
  bytes: number
  /** The schematic set this board is linked to, from board.yaml. */
  schematic?: { set: string; same_revision: boolean; note?: string } | null
  /** The board has checked port pinouts. Missing in older files. */
  ports?: boolean
  /** How many part values this project added (values.yaml), and their sources. */
  values?: { count: number; from: string[] }
  /** Who made the 3D models drawn on this board, when it has any. */
  models?: { by: string; licence: string; url?: string; licence_url?: string; parts?: string[] }[]
}

/** Present only in the offline file: every board embedded, so nothing is fetched. */
export interface Embedded { index: BoardMeta[]; boards: Record<string, BoardData>; models?: Record<string, MeshData>; previews?: Record<string, import('./preview').Preview> }
declare global { var ABV_DATA: Embedded | undefined }

/** How a port's connector is drawn: a D-sub by its standard numbering, a header from the board's pads, or a table only. */
export type Connector = { type: 'dsub'; pins: number; gender: 'male' | 'female' } | { type: 'pads' } | { type: 'table'; why: string }
/** agree / differ: the board's named net matches (the pinout's or its own sheet's name) or not; noname: the board's net has
 *  only an automatic name; open: no net on the board's pad; nopad: no such pad; nc: not connected on both; unknown: the
 *  pinout's signal is not confirmed; disputed: the board's netlist and copper disagree at the pin, so its net is not known. */
export type PinStatus = 'agree' | 'differ' | 'noname' | 'open' | 'nopad' | 'nc' | 'unknown' | 'disputed'
/** [pin, signal (null: not confirmed; 'NC': not connected), description, why not confirmed, source keys, board net, status,
 *  note on a difference, the name the board's own schematic prints at the pin (null: none, or not read)] */
export type PortPin = [n: string, signal: string | null, desc: string | null, why: string | null, src: string[], net: string | null, status: PinStatus, note: string | null, sheet?: string | null]
/** sheet: the board's own schematic the pin names were read from: its title, PDF page (1-based) and whether it is the board's revision. */
export interface Port { ref: string; port: string; name: string; connector: Connector; note: string | null; checked: string | null; sheet?: { page: number; title: string; same_revision: boolean } | null; pins: PortPin[] }
export interface Pinouts { sources: Record<string, { cite: string; url: string }>; ports: Port[] }
/** A pin the netlist and its copper disagree on: [ref, pin, netlist name, the copper's net or -1, what else the copper
 *  joins: [name ('' for none), pins, up to 8 of them], the pin's own name first, and, on a board with a schematic, what the
 *  sheet has at the pin: [name ('NC' not connected, '' unknown), page (0-based), x, y] or null]. */
export type Dispute = [string, string, string, number, ([string, number, string[]][])?, ([string, number, number, number] | null)?]
/** Where on the schematic: page (0-based) and a spot (a pin stub's outer end) in PDF points, y down. */
export type SheetSpot = [page: number, x: number, y: number]

export type PinDir = 'in' | 'out' | 'both' | 'tri' | 'oc' | 'oe' | 'supply' | 'passive' | 'nc' | 'unknown'
export interface ChipKind { about: string; src: string[]; pins: Record<string, [name: string, dir: PinDir]>
  /** Output pin: the pins its signal comes from, and the pins that switch it. */
  makes: Record<string, [from: string[], by: string[]]> }
export interface Chips { sources: Record<string, string>; on: Record<string, string>; kinds: Record<string, ChipKind>
  /** Parts whose value names a chip here, but which the board does not bear out, and why. */
  refused?: Record<string, string> }
