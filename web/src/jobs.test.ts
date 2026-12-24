import { existsSync, readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { buildModel } from './model'
import { bitsText, drdBit, gap, isResetName, jobOn, jobsFor, JOBS, plusPad, SOURCES, type JobId } from './jobs'
import type { BoardData, Part } from './types'

const job = (id: JobId) => JOBS.find(j => j.id === id)!
/** A small board: Gary, two DRAM halves on DRD lines, a ROM, a reset net, an electrolytic and a battery. */
function board(over: Partial<BoardData> = {}): BoardData {
  const pad = (n: string, x: number, net: number, y = 1000): Part[3][number] => [n, x, y, 100, 100, 0, 0, 2, net]
  return {
    format: 1, id: 'jt', nets: ['GND', '_RESET', 'DRD0', 'DRD-1', '/x/DRD_2', 'A1', 'VCC', 'Net-(C1-Pad1)', '_BURST'],
    parts: [
      ['U5', 'GARY 5719', 0, [pad('1', 100, 1), pad('2', 300, 8)], []],
      ['U16', 'DRAM 256Kx4', 0, [pad('1', 1000, 2), pad('2', 1100, 3), pad('3', 1200, 6), pad('4', 1300, 0)], []],
      ['U17', 'DRAM 256Kx4', 0, [pad('1', 1500, 4)], []],
      ['U9', '', 0, [pad('1', 1700, 2)], []],                       // on a data line, its job not in the data
      ['U6', 'Kickstart ROM', 0, [pad('1', 2000, 5), pad('2', 2100, 6), pad('3', 2200, 0), pad('4', 2300, 1)], []],
      ['C1', '470uF 16V', 0, [pad('1', 3000, 7), pad('2', 3200, 0)], [], [2900, 900, 3300, 900, 3300, 1100, 1100, 'radial', 'radial', [-100, 0]]],
      ['C2', '22uF', 0, [pad('1', 3500, 6), pad('2', 3700, 0)], [], [3400, 900, 3800, 900, 3800, 1100, 1100, 'radial', 'radial']],
      ['BT1', '3.6V NiCd', 0, [pad('1', 5000, 6, 3000), pad('2', 5200, 0, 3000)], []],
      ['R1', '10K', 0, [pad('1', 5000, 6, 4500)], []],              // 14 mm below the battery
      ['R2', '10K', 0, [pad('1', 5000, 6, 9000)], []],              // too far
    ],
    vias: [], tracks: [], polys: [], outline: [[0, 0, 10000, 0, 10000, 10000, 0, 10000]], power: [0, 6],
    ...over,
  }
}

describe('the rules', () => {
  it('knows a reset by its name, with or without a sheet path and prefix', () => {
    for (const n of ['_RESET', 'RESET', '~RESET', '-RESET', '/RESET', '_RST', '-RST', '_KBRST', '_KB_RESET', '~KBRESET', '_IORST', '/parallel/_IORST', '_CPURST', '_FPURST', '_BUSRST', 'CC_RESET'])
      expect(isResetName(n), n).toBe(true)
    for (const n of ['BURST', '_BURST', '_ERST', '_BRST', 'RESDRV', '_CENRST', 'SCTRL_RST', 'ORSTRW', 'Net-(U1-RESET)', 'RESET2'])
      expect(isResetName(n), n).toBe(false)
  })
  it('reads the bit of a chip RAM data line', () => {
    expect([drdBit('DRD3'), drdBit('DRD-12'), drdBit('DRD_0'), drdBit('/chipram/DRD7'), drdBit('D3'), drdBit('DRDA')]).toEqual([3, 12, 0, 7, null, null])
    expect(bitsText([3, 1, 0, 2, 8, 10, 9])).toBe('D0-D3, D8-D10')
    expect(bitsText([0, 2, 3])).toBe('D0, D2-D3')
  })
  it('measures the gap between two parts\' boxes', () => {
    const m = buildModel(board()), p = (r: string) => m.parts.find(o => o.ref === r)!
    expect(gap(p('BT1'), p('R1'))).toBe(1400)
    expect(gap(p('C1'), p('C1'))).toBe(0)
  })
  it('finds the plus pad from the body\'s plus vector, and says nothing when the data has none', () => {
    const m = buildModel(board()), p = (r: string) => m.parts.find(o => o.ref === r)!
    expect(plusPad(p('C1'))?.n).toBe('1')
    expect(plusPad(p('C2'))).toBeNull()
    expect(plusPad(p('R1'))).toBeNull()
  })
})

describe('each job on a small board', () => {
  const m = buildModel(board())
  it('black screen: the reset nets by name and every part on them, never BURST', () => {
    const r = jobOn(m, job('black')); expect(r.ok).toBe(true); if (!r.ok) return
    expect(r.view.nets.map(n => m.data.nets[n])).toEqual(['_RESET'])
    expect(r.view.parts.map(x => x.part.ref)).toEqual(['U5', 'U6'])
    expect(r.view.parts[0].note).toBe('_RESET pin 1')
  })
  it('green screen: the DRAM on DRD lines with its bits; an unnamed chip on them is listed, not boxed', () => {
    const r = jobOn(m, job('green')); expect(r.ok).toBe(true); if (!r.ok) return
    expect(r.view.parts.map(x => [x.part.ref, x.note])).toEqual([['U16', 'D0-D1'], ['U17', 'D2']])
    expect(r.view.also.map(o => o.ref)).toEqual(['U9'])
  })
  it('red screen: the ROM and its signals, without power and ground', () => {
    const r = jobOn(m, job('red')); expect(r.ok).toBe(true); if (!r.ok) return
    expect(r.view.parts.map(x => x.part.ref)).toEqual(['U6'])
    expect(r.view.nets.map(n => m.data.nets[n]).sort()).toEqual(['A1', '_RESET'])
  })
  it('recap: every electrolytic with its value and plus end', () => {
    const r = jobOn(m, job('recap')); expect(r.ok).toBe(true); if (!r.ok) return
    expect(r.view.parts.map(x => [x.part.ref, x.note])).toEqual([['C1', '470uF 16V, plus: pin 1'], ['C2', '22uF, plus end not known']])
  })
  it('recap: a capacitor lying on two leads counts only when the data marks its plus end', () => {
    for (const [out, want] of [[[-1400, 0], true], [undefined, false]] as const) {
      const d = board(), c = d.parts.find(p => p[0] === 'C1')!; c[5] = [0, 0, 2800, 0, 2800, 800, 800, 'radial', 'axial', ...(out ? [out] : [])] as never
      const r = jobOn(buildModel(d), job('recap')); expect(r.ok && r.view.parts.some(x => x.part.ref === 'C1')).toBe(want)
    }
  })
  it('battery: the battery first, then the parts within 20 mm, closest first', () => {
    const r = jobOn(m, job('battery')); expect(r.ok).toBe(true); if (!r.ok) return
    expect(r.view.parts.map(x => x.part.ref)).toEqual(['BT1', 'R1'])
    expect(r.view.parts[1].note).toBe('14 mm away')
    expect(r.view.area).toEqual([4950 - 2000, 2950 - 2000, 5250 + 2000, 3050 + 2000])
  })
  it('a battery with no type in the data says to check that one is fitted', () => {
    const d = board(); d.parts[7][1] = ''
    const r = jobOn(buildModel(d), job('battery')); expect(r.ok && r.view.parts[0].note).toMatch(/check that one is fitted/)
  })
  it('leaves a job out, with why, where the data cannot say', () => {
    const d = board({ nets: ['GND', 'RES', 'D0', 'D1', 'D2', 'A1', 'VCC', 'N', 'X'] })
    d.parts = d.parts.filter(p => !['U6', 'C1', 'C2', 'BT1'].includes(p[0]))
    const out = Object.fromEntries(jobsFor(buildModel(d)).map(r => [r.ok ? r.view.def.id : r.def.id, r.ok ? 'shown' : r.why]))
    expect(out).toEqual({ black: 'no signal on this board is named as a reset', green: 'no RAM chip here is on a signal named as a chip RAM data line (DRD)',
      red: 'the data names no Kickstart ROM on this board', recap: 'the data marks no electrolytic capacitor on this board', battery: 'no battery on this board' })
  })
  it('the symptoms are only for an Amiga main board: never on a card', () => {
    const d = board(); d.parts = d.parts.filter(p => p[0] !== 'U5')
    const r = jobsFor(buildModel(d)).filter(x => !x.ok).map(x => !x.ok && x.def.id)
    expect(r).toEqual(['black', 'green', 'red'])
  })
  it('every job links at least one source, each a full https link', () => {
    for (const j of JOBS) { expect(j.src.length).toBeGreaterThan(0); for (const s of j.src) expect(SOURCES[s].url).toMatch(/^https:\/\//) }
  })
})

/* The real boards, as built (tools/build.py writes dist/data). Which jobs each board gets: the table in HANDOFF.md. */
const DIR = '../dist/data/'
const SHOWN: Record<string, JobId[]> = {
  a2000: ['black', 'green', 'red', 'recap', 'battery'], a500p: ['black', 'green', 'red', 'recap', 'battery'], rea3000: ['black', 'green', 'red', 'recap', 'battery'],
  'a500-r8a': ['black', 'green', 'recap', 'battery'], 'a1200-r1d1': ['black', 'green', 'recap', 'battery'], 'a1200-r2b': ['black', 'green', 'recap', 'battery'],
  a4000: ['black', 'red', 'recap', 'battery'], 'a4000-r2': ['black', 'red', 'recap', 'battery'], 'a4000-rb-chris': ['black', 'red', 'recap', 'battery'], rea4000cr: ['black', 'red', 'recap', 'battery'],
  'a4000t-r4': ['black', 'recap', 'battery'], 'a600-r2a': ['black', 'red', 'recap'], 'cd32-r3': ['black', 'red', 'recap'], 'cd32-r41': ['black', 'red', 'recap'],
  'a1200-clone': ['red', 'recap'], recd32: ['red', 'recap'], a2386: ['battery'], a4092: ['recap'], a4770: ['recap'], 'a3000-daughterboard': ['recap'],
  'rea1200-r10': ['red', 'recap'], 'rea1200-r11': ['red', 'recap'], 'rea1200-r12': ['red', 'recap'], 'rea1200-r14': ['red', 'recap'], 'rea1200-r141': ['red', 'recap'],
  'rea1200-r15': ['red', 'recap'], 'rea1200-r17': ['red', 'recap'], 'rea4091-r4': ['recap'], 'rea4091-r3': ['recap'], 'rea4091-mini': ['recap'],
}
const real = (id: string) => buildModel(JSON.parse(readFileSync(DIR + id + '.json', 'utf8')) as BoardData)
describe.skipIf(!existsSync(DIR + 'a2000.json'))('the real boards', () => {
  it('each board gets the jobs its data supports', () => {
    for (const [id, want] of Object.entries(SHOWN)) expect(jobsFor(real(id)).filter(r => r.ok).map(r => r.ok && r.view.def.id), id).toEqual(want)
  })
  it('A2000: chip RAM U501 to U508, four bits each; the ROM U500; the CPU near the battery', () => {
    const m = real('a2000'), g = jobOn(m, job('green')), r = jobOn(m, job('red')), b = jobOn(m, job('battery'))
    expect(g.ok && g.view.parts.map(x => x.part.ref + ' ' + x.note).slice(0, 2)).toEqual(['U501 D0-D3', 'U502 D4-D7'])
    expect(g.ok && g.view.parts.length).toBe(8)
    expect(r.ok && r.view.parts.map(x => x.part.ref)).toEqual(['U500'])
    expect(b.ok && b.view.parts.slice(0, 2).map(x => x.part.ref)).toEqual(['BT800', 'U100'])
  })
  it('A4000: both Kickstart ROMs; the reset signals include _KBRST and _CPURST but not BURST', () => {
    const m = real('a4000'), r = jobOn(m, job('red')), k = jobOn(m, job('black'))
    expect(r.ok && r.view.parts.map(x => x.part.ref)).toEqual(['U175', 'U176'])
    const names = k.ok ? k.view.nets.map(n => m.data.nets[n]) : []
    expect(names).toContain('_KBRST'); expect(names).toContain('_CPURST'); expect(names).not.toContain('BURST')
  })
  it('A1200 Rev 1D.1: only U19 is named as RAM; U16 to U18 are on the data lines with no job in the data', () => {
    const g = jobOn(real('a1200-r1d1'), job('green'))
    expect(g.ok && g.view.parts.map(x => x.part.ref)).toEqual(['U19'])
    expect(g.ok && g.view.also.map(o => o.ref)).toEqual(['U16', 'U17', 'U18'])
  })
})
