import { describe, expect, it } from 'vitest'
import { copyPicture, pictureName } from './picture'

describe('the picture file name', () => {
  it('is the board, then the open part or the newest signal', () => {
    expect(pictureName('a4000', null, [])).toBe('a4000.png')
    expect(pictureName('a4000', 'U152', ['_KBRST'])).toBe('a4000-U152.png')
    expect(pictureName('a4000', null, ['_KBRST', 'A1'])).toBe('a4000-_KBRST.png')
    expect(pictureName('a4000', 'U152', [], true)).toBe('a4000-U152-3d.png')
  })
  it('keeps only characters every file system takes', () => {
    expect(pictureName('a2000', null, ['Net-(CN7-10)'])).toBe('a2000-Net-_CN7-10_.png')
    expect(pictureName('x', null, ['A/B:C*?"<>|'])).toBe('x-A_B_C_.png')
  })
})

describe('copying the picture', () => {
  const blob = () => Promise.resolve(new Blob(['png'], { type: 'image/png' }))
  class Item { constructor(readonly items: Record<string, Promise<Blob>>) {} }
  it('copies to the clipboard where it can', async () => {
    const got: Item[][] = [], saved: string[] = []
    const r = await copyPicture(blob(), 'a.png', { clipboard: { write: async (x: unknown) => { got.push(x as Item[]) } }, Item, save: (_b, n) => { saved.push(n) } })
    expect(r).toBe('copied'); expect(saved).toEqual([]); expect(Object.keys(got[0][0].items)).toEqual(['image/png'])
  })
  it('saves a file where there is no clipboard for pictures', async () => {
    const saved: string[] = []
    expect(await copyPicture(blob(), 'a.png', { clipboard: undefined, Item: undefined, save: (_b, n) => { saved.push(n) } })).toBe('saved')
    expect(saved).toEqual(['a.png'])
  })
  it('saves a file when the clipboard refuses', async () => {
    const saved: string[] = []
    const r = await copyPicture(blob(), 'a.png', { clipboard: { write: async () => { throw new Error('denied') } }, Item, save: (_b, n) => { saved.push(n) } })
    expect(r).toBe('saved'); expect(saved).toEqual(['a.png'])
  })
})
