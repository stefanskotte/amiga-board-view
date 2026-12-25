/** Test questions made from a board's own netlist, so a board that is added has them without anyone writing any.
 *  And what the agent will not know about a board, so whoever adds it can fill it in or leave it knowingly. */
import type { Model, PadM } from '../src/model'
import { kindOf } from '../src/names'
import { natural } from '../src/search'
import { isRail, partLine, pinInfo, portOf, resolvePoint, signalOf } from '../mcp/board'
import { kindOn } from '../mcp/roles'
import { trace } from '../mcp/trace'
import type { Case } from './grade'

const PLUG = /^(X?CN|J|P|XCN|SL)\d/i, IDLE = /^(NC|GND|\+|-\d|not confirmed)/i
interface Way { pad: PadM; refs: string[]; chip: string }
/** The shortest way from a connector pin to a chip: the parts in a row, the connector first and the chip last. */
export function way(m: Model, pad: PadM): Way | null {
  if (pad.net < 0 || isRail(m, pad.net)) return null
  const t = trace(m, resolvePoint(m, `${pad.part.ref}.${pad.n}`), 5)
  const end = t.ends.map(e => ({ ...e, ref: e.part.split(' ')[0] })).filter(e => /^(U|IC|HY)\d/i.test(e.ref)).sort((a, b) => a.step - b.step || natural(a.ref, b.ref))[0]; if (!end) return null
  const refs = [end.ref]
  for (let at = t.signals.find(s => s.signal.name === end.signal && s.step === end.step); at?.by; at = t.signals.find(s => s.signal.name === at!.by!.from_signal && s.step === at!.step - 1)) refs.unshift(at.by.ref)
  return { pad, refs: [pad.part.ref, ...refs], chip: end.ref }
}
/** A signal that comes in over the board's card edge and that every chip here only receives. Its source is on another board,
 *  so "what is between it and its chip" has no answer here. A pin whose direction is not known counts as a possible source. */
const fromElsewhere = (m: Model, net: number) => { const on = m.nets[net].pins, chips = on.filter(d => kindOf(d.part.ref) === 0)
  return on.some(d => /^EDGE\d/i.test(d.part.ref)) && chips.length > 0 && chips.every(d => kindOn(m, d.part.ref)?.pins[d.n]?.[1] === 'in') }
/** Up to n questions, each on another connector: the ways with the most parts first, as they ask the most. Not one through a fuse: that is a supply. */
export function questions(m: Model, board: string, n = 2): Case[] {
  const best = new Map<string, Way>()
  for (const p of m.parts) {
    if (!PLUG.test(p.ref) || kindOf(p.ref) > 1) continue
    const port = portOf(m, p.ref)
    for (const d of [...p.pads].sort((a, b) => natural(a.n, b.n))) {
      if (!d.n || p.pads.filter(x => x.n === d.n).length > 1 || IDLE.test(port?.pins.find(x => x[0] === d.n)?.[1] ?? '') || d.net >= 0 && fromElsewhere(m, d.net)) continue
      const w = way(m, d), old = best.get(p.ref); if (w && w.refs.length <= 6 && !w.refs.some(r => /^F\d/i.test(r)) && (!old || w.refs.length > old.refs.length)) best.set(p.ref, w)
    }
  }
  return [...best.values()].sort((a, b) => Number(!!portOf(m, b.pad.part.ref)) - Number(!!portOf(m, a.pad.part.ref)) || b.refs.length - a.refs.length || natural(a.pad.part.ref, b.pad.part.ref)).slice(0, n).map(w => {
    const at = `${w.pad.part.ref} ${m.pin} ${w.pad.n}`, what = portOf(m, w.pad.part.ref)?.pins.find(x => x[0] === w.pad.n)?.[1]
    return { id: `${board}:${w.pad.part.ref}.${w.pad.n}`, board, path: w.refs, turns: [{ say: `The signal on ${at}${what ? ` (${what})` : ''} is dead. Which parts are between it and its chip, and what should I check?`, must: w.refs.slice(1), next: [...w.refs, signalOf(m, w.pad.net).name] }] }
  })
}

/** What the agent has to go on, and what it lacks. */
export function readiness(m: Model, schematic: boolean) {
  const chips = m.parts.filter(p => /^(U|IC)\d/i.test(p.ref)), plugs = m.parts.filter(p => PLUG.test(p.ref) && p.pads.length > 4)
  const pads = m.parts.flatMap(p => p.pads), state = (s: string) => pads.filter(d => pinInfo(m, d).status === s).length
  return { chips: chips.length, chips_without_a_name: chips.filter(p => partLine(m, p) === p.ref).map(p => p.ref), ports_with_pin_functions: m.data.pinouts?.ports.length ?? 0,
    connectors_without: plugs.filter(p => !portOf(m, p.ref)).map(p => p.ref), chips_with_pin_roles: Object.keys(m.data.chips?.on ?? {}).length, chips_whose_pins_do_not_fit: m.data.chips?.refused ?? {}, signals: m.nets.length, signals_without_a_name: m.nets.filter((_, n) => m.nets[n].pins.length > 1 && !signalOf(m, n).named).length, disputed_pins: state('disputed'), schematic, real_pin_numbers: m.pin === 'pin' }
}
