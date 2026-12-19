/** Undo for note deletes and moves: the newest first, each step once. The toast offers the last one for 8 seconds;
 *  Ctrl/Cmd+Z takes the steps back in turn. */
export class Undo {
  private list: { label: string; run: () => void }[] = []
  get size() { return this.list.length }
  push(label: string, run: () => void) { this.list.push({ label, run }); if (this.list.length > 30) this.list.shift() }
  last() { return this.list.at(-1) ?? null }
  /** Undo the newest step; its label, or null when there is nothing to undo. */
  undo(): string | null { const s = this.list.pop(); if (!s) return null; s.run(); return s.label }
  clear() { this.list = [] }
}
