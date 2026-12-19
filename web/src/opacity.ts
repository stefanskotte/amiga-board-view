/** How strongly traces, parts and pins are drawn (Layers, 0..1), remembered in this browser as abv-opacity.
 *  Traces: tracks, copper areas and vias. Parts: footprint outlines and the printed silkscreen in 2D, the part bodies in 3D.
 *  Pins: the pads. Chosen signals, the ground and unconnected marks and hit-testing are not affected. */
export interface Opacity { tracks: number; parts: number; pins: number }
export const FULL: Opacity = { tracks: 1, parts: 1, pins: 1 }
const KEY = 'abv-opacity'
type Store = Pick<Storage, 'getItem' | 'setItem'> | null

const clamp = (v: unknown) => typeof v === 'number' && isFinite(v) ? Math.max(0, Math.min(1, v)) : 1
export function loadOpacity(s: Store): Opacity {
  try {
    const o = JSON.parse(s?.getItem(KEY) ?? 'null')
    if (!o || typeof o !== 'object') return { ...FULL }
    return { tracks: clamp(o.tracks), parts: clamp(o.parts), pins: clamp(o.pins) }
  } catch { return { ...FULL } }
}
export function saveOpacity(s: Store, o: Opacity) { try { s?.setItem(KEY, JSON.stringify(o)) } catch { /* not kept */ } }
