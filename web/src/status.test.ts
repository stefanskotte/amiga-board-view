import { describe, expect, it } from 'vitest'
import { nextStatus, STATUS, statusOfKey } from './status'

describe('status keys', () => {
  it('1, 2 and 3 are OK, Bad and Check', () => {
    expect(['1', '2', '3', '4'].map(statusOfKey)).toEqual(['ok', 'bad', 'check', null])
  })
  it('the same key again clears the status, another key changes it', () => {
    expect(nextStatus(undefined, 'ok')).toBe('ok')
    expect(nextStatus('ok', 'ok')).toBeUndefined()
    expect(nextStatus('ok', 'bad')).toBe('bad')
  })
  it('each status has its own shape and word, not only a colour', () => {
    const shapes = new Set(Object.values(STATUS).map(s => s.shape)), words = new Set(Object.values(STATUS).map(s => s.word))
    expect(shapes.size).toBe(3); expect(words.size).toBe(3)
  })
})
