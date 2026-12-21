import { describe, expect, it } from 'vitest'
import { layerOn, padOn, throughOn } from './copper'

describe('copper layer switches', () => {
  it('shows every layer when nothing is switched (the default)', () => {
    for (const L of [0, 1, 2, 3]) expect(layerOn(undefined, L)).toBe(true)
    expect(throughOn(undefined)).toBe(true)
    for (const L of [0, 1, 2]) expect(padOn(undefined, L)).toBe(true)
  })
  it('hides only the layer switched off', () => {
    const c = [false, true, true, true]
    expect(layerOn(c, 0)).toBe(false); expect(layerOn(c, 1)).toBe(true); expect(layerOn(c, 2)).toBe(true)
    expect(padOn(c, 0)).toBe(false); expect(padOn(c, 1)).toBe(true)
  })
  it('keeps through-hole pads and vias while any layer they pass through is shown', () => {
    expect(padOn([false, false, true, false], 2)).toBe(true)
    expect(throughOn([false, false, false, true])).toBe(true)
    expect(padOn([false, false, false, false], 2)).toBe(false)
    expect(throughOn([false, false, false, false])).toBe(false)
  })
})
