import { describe, expect, it } from 'vitest'
import { statsWanted } from './stats'

describe('statsWanted', () => {
  it('counts visits on the public site', () => {
    expect(statsWanted({ protocol: 'https:', hostname: 'amigainfo.com' }, false, null)).toBe(true)
  })
  it('never in the offline file, which must work with no network', () => {
    expect(statsWanted({ protocol: 'file:', hostname: '' }, true, null)).toBe(false)
    expect(statsWanted({ protocol: 'https:', hostname: 'amigainfo.com' }, true, null)).toBe(false)
  })
  it('never on a local copy, test server, preview or someone else\'s copy of the site', () => {
    for (const h of ['localhost', '127.0.0.1', '192.168.1.20', 'abv.test', 'amiga-board-view-git-x.vercel.app', 'mirror.example.org'])
      expect(statsWanted({ protocol: 'https:', hostname: h }, false, null)).toBe(false)
  })
  it('on each of the project\'s own addresses', () => {
    for (const h of ['amigainfo.com', 'www.amigainfo.com', 'amiga-board-view.vercel.app']) expect(statsWanted({ protocol: 'https:', hostname: h }, false, null)).toBe(true)
  })
  it('not for a visitor who said "don\'t count me"', () => {
    expect(statsWanted({ protocol: 'https:', hostname: 'amigainfo.com' }, false, 'true')).toBe(false)
  })
})
