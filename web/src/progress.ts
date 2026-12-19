/* Build progress of one board, kept in this browser. Each part stores when it was last ticked or unticked; the latest
   wins, across tabs and on import, so an untick or a reset never comes back from another tab or an older export. */
import type { KV } from './notes'

/** Where a project's build ticks are stored. The default project ('') keeps the key used before projects. */
export const buildKey = (board: string, scope: string) => 'abv-build:' + board + (scope ? '@' + scope : '')
export type Ticks = Record<string, [on: 0 | 1, time: number]>

interface Stored { format: 1; board: string; at: Record<string, [on: 0 | 1, time: number]> }

export class Progress {
  private at: Stored['at'] = {}
  saved: boolean
  /** scope: the project; '' is the board's default project, stored as before projects. */
  constructor(readonly board: string, private kv: KV | null, private now: () => number = Date.now, readonly scope = '') {
    this.saved = !!kv
    this.merge(this.read())
  }
  get key() { return buildKey(this.board, this.scope) }
  private read(): Stored['at'] {
    try { const t = this.kv?.getItem(this.key); const s = t ? JSON.parse(t) as Stored : null; return s?.format === 1 && s.at ? s.at : {} }
    catch { return {} }
  }
  /** Take every entry that is newer than ours. Returns how many parts became placed. */
  private merge(other: Stored['at']): number {
    let added = 0
    for (const [ref, v] of Object.entries(other)) {
      if (!Array.isArray(v) || typeof v[1] !== 'number') continue
      const mine = this.at[ref]
      if (!mine || v[1] > mine[1]) { if (v[0] && !mine?.[0]) added++; this.at[ref] = [v[0] ? 1 : 0, v[1]] }
    }
    return added
  }
  private write() {
    if (!this.kv) return
    this.merge(this.read())
    try { this.kv.setItem(this.key, JSON.stringify({ format: 1, board: this.board, at: this.at } satisfies Stored)) }
    catch { this.saved = false }
  }
  has(ref: string) { return this.at[ref]?.[0] === 1 }
  set(ref: string, on: boolean) { this.setMany([ref], on) }
  setMany(refs: string[], on: boolean) {
    this.merge(this.read())
    const t = this.now(); for (const r of refs) this.at[r] = [on ? 1 : 0, t]
    this.write()
  }
  count(refs: string[]) { let n = 0; for (const r of refs) if (this.has(r)) n++; return n }
  placed(): Set<string> { return new Set(Object.keys(this.at).filter(r => this.has(r))) }
  reset() { this.merge(this.read()); this.setMany(Object.keys(this.at), false) }
  /** Take in what another tab stored. */
  reload() { this.merge(this.read()) }
  export(): string { return JSON.stringify({ format: 1, board: this.board, at: this.at } satisfies Stored, null, 1) }
  import(text: string): { added: number } {
    let s: Stored
    try { s = JSON.parse(text) } catch { throw new Error('This is not a build progress file.') }
    if (s?.format !== 1 || typeof s.at !== 'object' || s.at === null || Array.isArray(s.at)) throw new Error('This is not a build progress file.')
    if (s.board !== this.board) throw new Error(`This is build progress for board ${s.board}, not ${this.board}.`)
    this.merge(this.read()); const added = this.merge(s.at); this.write()
    return { added }
  }
}
