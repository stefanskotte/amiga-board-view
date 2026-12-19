/** Dark sheet in the schematic pane: the page drawn light on dark. Off by default, remembered in this browser as abv-schdark.
 *  Only the sheet is inverted, never the highlights drawn over it, so a signal keeps the colour it has on the board. */
type Store = Pick<Storage, 'getItem' | 'setItem'> | null
const KEY = 'abv-schdark'
/** The canvas filter for the sheet: invert, then turn the hues half way round, so red stays red and blue stays blue. */
export const SCH_DARK = 'invert(1) hue-rotate(180deg)'
export function schDark(s: Store) { try { return s?.getItem(KEY) === '1' } catch { return false } }
export function setSchDark(s: Store, on: boolean) { try { s?.setItem(KEY, on ? '1' : '0') } catch { /* not kept */ } }
