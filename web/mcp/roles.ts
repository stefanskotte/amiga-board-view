/** What a chip's pin does, from chips/*.yaml, for the chips tools/chips.py proved on this board. A pin it has nothing on gets nothing. */
import type { Model } from '../src/model'
import type { ChipKind, PinDir } from '../src/types'
import { signalOf } from './board'

const SAY: Partial<Record<PinDir, string>> = { in: 'input', out: 'output', both: 'input and output', tri: 'output that can let go (three-state)', oc: 'open-collector output: pulls low, needs a pull-up to go high', oe: 'open-emitter output', supply: 'supply', nc: 'not connected inside the chip', unknown: 'direction not known' }
export const kindOn = (m: Model, ref: string): ChipKind | undefined => { const c = m.data.chips; return c && c.kinds[c.on[ref]] }
export interface Role { chip_pin: string; role: string
  /** For an output: the pins its signal comes from and the ones that switch it. For an input: the outputs it goes to. */
  comes_from?: string[]; switched_by?: string[]; goes_to?: string[] }
const names = (m: Model, ref: string, k: ChipKind, pins: string[]) => pins.map(n => {
  const net = m.parts.find(p => p.ref === ref)?.pads.find(d => d.n === n)?.net ?? -1
  return `${ref}.${n}${k.pins[n]?.[0] ? ` ${k.pins[n][0]}` : ''} (${net < 0 ? 'unknown signal' : signalOf(m, net).name})` })
export function roleOf(m: Model, ref: string, pin: string): Role | undefined {
  const k = kindOn(m, ref), p = k?.pins[pin]; if (!k || !p || !SAY[p[1]]) return
  const made = k.makes[pin], to = Object.keys(k.makes).filter(o => k.makes[o][0].includes(pin)), on = Object.keys(k.makes).filter(o => k.makes[o][1].includes(pin))
  return { chip_pin: p[0], role: SAY[p[1]]!, ...made?.[0].length ? { comes_from: names(m, ref, k, made[0]) } : {}, ...made?.[1].length ? { switched_by: names(m, ref, k, made[1]) } : {},
    ...to.length ? { goes_to: names(m, ref, k, to) } : on.length ? { goes_to: [`switches ${names(m, ref, k, on).join(', ')}`] } : {} }
}
