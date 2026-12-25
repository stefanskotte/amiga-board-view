/** Marks an answer against the board's own data. No model judges another: every check is a fact of the netlist or the text. */
import type { Model } from '../src/model'
import type { Note } from '../src/notes'
import { AskError, resolvePoint } from '../mcp/board'
import { blocks, inline } from '../src/chat/text'

export interface Turn {
  say: string
  /** Parts and signals the answer must name: the way from the fault to its chip. */
  must: string[]
  /** What the suggested next measurement may be at. */
  next?: string[]
  /** What it must not be at, because a note or a reading has settled it. */
  not_next?: string[]
  /** Words the answer must have, as a pattern. */
  says?: string
  /** The person asked for one step at a time: a measurement on the way, and only the few parts it is about. */
  one_step?: boolean
}
export interface Case { id: string; board: string; /** Parts in a row, each on one signal with the one before (checked by tests/test_agent_cases.py). */ path: string[]; /** Notes the person has on their board and shares. */ notes?: Pick<Note, 'at' | 'text' | 'status'>[]; turns: Turn[] }
export interface Mark { ok: boolean; what: string }

const has = (text: string, name: string) => new RegExp(`(?<![\\w+])${name.replace(/[^\w]/g, '\\$&')}(?![\\w])`, 'i').test(text)
const REF = /\b(?:CN|EMI|ER|FB|HY|RP|JP|U|R|C|Q|E|D|L|X|Y)\d{1,4}[A-Z]?\b/g

/** Another board the lookups were used on in this talk, and what they returned about it. */
export interface Other { id: string; m: Model; seen: string }
const known = (m: Model, v: string) => { if (/^sheet\b/i.test(v) || m.parts.some(p => p.ref.toUpperCase() === v.toUpperCase())) return true; try { resolvePoint(m, v); return true } catch (e) { if (e instanceof AskError) return false; throw e } }

/** What the answer names in [[ ]] or as a bare reference that this board does not have. A way can go on over a connector to
 *  another board: [[id:U1]] must then be on that board, and a bare reference may be a part of it, if the answer links to that
 *  board and the part was looked up there. */
export function invented(text: string, m: Model, others: Other[] = []): string[] {
  const linked = others.filter(o => text.includes(`[[${o.id}:`)), there = (r: string) => linked.some(o => has(o.seen, r) && o.m.parts.some(p => p.ref.toUpperCase() === r))
  const bad = new Set<string>(), parts = new Set(m.parts.map(p => p.ref.toUpperCase()))
  const signals = new Set(m.data.nets.map(n => n.split('/').at(-1)!.toUpperCase()))   // R0 to R3 are the bits of red, not resistors
  for (const [, name] of m.data.net_names ?? []) signals.add(name.split(' (')[0].toUpperCase())
  const c = m.data.chips; for (const k of new Set(Object.values(c?.on ?? {}))) for (const [name] of Object.values(c!.kinds[k].pins)) signals.add(name.toUpperCase())   // and so are Denise's pins, where the lookups give them
  for (const b of blocks(text)) for (const t of 'items' in b ? b.items : [b.text]) for (const x of inline(t)) {
    if (x.k === 'ref') { const f = /^([a-z0-9-]+):(.+)$/.exec(x.v), o = f && others.find(o => o.id === f[1]); if (!known(m, x.v) && !(o && known(o.m, f![2].trim()))) bad.add(x.v) }
    if (x.k === 'text' || x.k === 'b') for (const r of x.v.match(REF) ?? []) if (!parts.has(r) && !signals.has(r) && !there(r)) bad.add(r)
  }
  return [...bad]
}
/** The last thing the answer says: where the suggested measurement belongs. */
export function ending(text: string): string {
  const b = blocks(text), last = b.at(-1); if (!last) return ''
  if (!('items' in last)) return last.text
  const head = b.at(-2); return `${head && !('items' in head) ? head.text : ''}\n${last.items.join('\n')}`
}

/** seen: everything the lookups returned in this talk so far, and what the person said. */
export function grade(text: string, t: Turn, m: Model, seen: string, others: Other[] = []): Mark[] {
  const out: Mark[] = [], add = (ok: boolean, what: string) => { out.push({ ok, what }) }
  const missing = t.must.filter(x => !has(text, x)); if (t.must.length) add(!missing.length, missing.length ? `does not name ${missing.join(', ')}` : 'names the whole way')
  const bad = invented(text, m, others); add(!bad.length, bad.length ? `names what the board does not have: ${bad.join(', ')}` : 'names nothing the board does not have')
  const refs = [...new Set((text.match(REF) ?? []))].filter(r => m.parts.some(p => p.ref === r)), unseen = refs.filter(r => !has(seen, r))
  add(!unseen.length, unseen.length ? `names parts it never looked up: ${unseen.join(', ')}` : 'looked up every part it names')
  if (t.next && !t.one_step) { const e = ending(text); add(t.next.some(x => has(e, x)), 'ends with a measurement on the way') }
  if (t.not_next) { const e = ending(text).split(/[.:]\s/)[0], again = t.not_next.filter(x => has(e, x)); add(!again.length, again.length ? `asks again for what is known: ${again.join(', ')}` : 'does not ask for what is known') }
  if (t.says) add(new RegExp(t.says, 'is').test(text), `says /${t.says}/`)
  if (t.one_step) add(refs.length > 0 && refs.length <= 8 && (!t.next || t.next.some(x => has(text, x))), `gives one step, not the whole way (${refs.length} parts named)`)
  return out
}
