import { describe, expect, it } from 'vitest'
import { Undo } from './undo'

describe('undo', () => {
  it('undoes the last action first, each once', () => {
    const u = new Undo(), done: string[] = []
    u.push('Note deleted', () => done.push('a')); u.push('Note moved', () => done.push('b'))
    expect(u.last()?.label).toBe('Note moved')
    expect(u.undo()).toBe('Note moved'); expect(u.undo()).toBe('Note deleted'); expect(u.undo()).toBeNull()
    expect(done).toEqual(['b', 'a'])
  })
  it('keeps at most 30 steps and can be cleared (another board)', () => {
    const u = new Undo(); for (let i = 0; i < 40; i++) u.push(String(i), () => {})
    expect(u.size).toBe(30); u.clear(); expect(u.undo()).toBeNull()
  })
})
