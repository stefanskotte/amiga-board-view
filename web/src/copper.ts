/** Which copper layers are shown (Layers > Copper layers), by layer number: 0 top, 1 bottom, 2 inner 1, 3 inner 2.
 *  Left out (undefined), or a layer the board lacks marked false, is how main.ts passes it; undefined shows everything.
 *  Not remembered across reloads, like the other layers. */
export type Copper = readonly boolean[] | undefined
/** The layer's own copper (tracks, copper areas, surface pads) is shown. */
export const layerOn = (c: Copper, L: number) => c?.[L] !== false
/** Vias and through-hole pads pass through every layer: shown while any of the board's layers is. */
export const throughOn = (c: Copper) => !c || c.some(Boolean)
/** A pad by its pad layer (0 top, 1 bottom, 2 through-hole). */
export const padOn = (c: Copper, L: number) => L === 2 ? throughOn(c) : layerOn(c, L)
