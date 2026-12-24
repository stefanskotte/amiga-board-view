/** Ground and unconnected pins, for the "Ground and unconnected pins" switch in Layers. Worked out from the board's own
 *  data only. A pin with no net (no known connection, or one the netlist and copper disagree on) is unknown: it is never
 *  counted as unconnected, and is not marked at all. */
import type { Model, PadM } from './model'

/** The marks' colours: ground pins filled, unconnected pins ringed and crossed (a shape no signal highlight uses). */
export const GND_COLOUR = '#22a35a', NC_COLOUR = '#ff4040'

const GROUND = new Set(['GND', 'GROUND', 'GNDA', 'GNDD', 'AGND', 'DGND', 'VSS', 'EARTH'])
/** A net name that says ground: GND or GROUND as a word of it (GND_AUDIO, T_GND, GNDA), VSS, or EARTH (the A3000 daughterboard's layout). */
export const groundName = (name: string) => name.toUpperCase().split(/[^A-Z0-9]+/).some(w => GROUND.has(w))

export interface PinMarks {
  /** Pins on a ground net: a net named plain GND or GROUND, or a power net named by hand (board.yaml) whose name says ground. */
  gnd: PadM[]
  /** Pins the data says go nowhere: the only pin on their net, with no track or via leaving it. Never on a copper-only board. */
  nc: PadM[]
  /** Pins with no net in the data (left unmarked: unknown is not unconnected). */
  unknown: number
  /** false on a copper-only board, where a missing line is not proof of no connection, so nothing is marked unconnected. */
  ncKnown: boolean
}

const cache = new WeakMap<Model, PinMarks>()
export function pinMarks(m: Model): PinMarks {
  const hit = cache.get(m); if (hit) return hit
  const d = m.data, power = new Set(d.power ?? [])
  const ground = (n: number) => { const s = d.nets[n]; return groundName(s) && (power.has(n) || /^(GND|GROUND)$/i.test(s)) }
  const copper = new Set<number>()   // nets with a track or a via: copper leaves the pad, so the pin goes somewhere
  for (const t of d.tracks) if (t[1].length + t[2].length + t[3].length + t[4].length) copper.add(t[0])
  for (const v of d.vias) copper.add(v[3])
  for (const p of d.polys) copper.add(p[1])
  const ncKnown = !d.copper_only, k: PinMarks = { gnd: [], nc: [], unknown: 0, ncKnown }
  for (const o of m.parts) for (const q of o.pads) {
    if (q.net < 0) { k.unknown++; continue }
    if (ground(q.net)) k.gnd.push(q)
    else if (ncKnown && m.nets[q.net].pins.length === 1 && !copper.has(q.net)) k.nc.push(q)
  }
  cache.set(m, k); return k
}
