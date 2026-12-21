import { describe, expect, it } from 'vitest'
import { cleanValue, generated, kindOf, openSignal, pairUnknown, valueText, NO_VALUE_WHY, disputeText, sameNetPassive, sameNetText, revisionNote, sheetText, addedValue, valuesNote } from './panel'
import type { BoardData, BoardMeta, Dispute } from './types'
import { recolour, type Palette } from './theme'

describe('part values', () => {
  it('drops catalogue prefixes so the chip name comes first', () => {
    expect(cleanValue('IC, SM, LSI, CIA 8520A-1')).toBe('CIA 8520A-1')
    expect(cleanValue('IC, PAULA 8364R7')).toBe('PAULA 8364R7')
  })
  it('keeps a value that is only a prefix-like word', () => {
    expect(cleanValue('IC')).toBe('IC')
    expect(cleanValue('10K')).toBe('10K')
  })
})

describe('generated signal names', () => {
  it('marks names a tool made up', () => {
    expect(generated('N$123')).toBe(true)
    expect(generated('Net-(U8-Pad1)')).toBe(true)
    expect(generated('_CPURESET')).toBe(false)
  })
})

describe('part kinds', () => {
  it('groups chips, connectors and the rest', () => {
    expect(kindOf('U400')).toBe(0)
    expect(kindOf('CN11')).toBe(1)
    expect(kindOf('J3')).toBe(1)
    expect(kindOf('R400')).toBe(2)
    expect(kindOf('C12')).toBe(2)
  })
})

describe('theme change', () => {
  it('keeps each followed signal at the same place in the new palette', () => {
    const a = { sel: ['#a', '#b', '#c'] } as Palette, b = { sel: ['#x', '#y', '#z'] } as Palette
    expect(recolour('#b', a, b)).toBe('#y')
    expect(recolour('#q', a, b)).toBe('#q')
  })
})

describe('which signal is open', () => {
  const sel = (...ns: number[]) => ns.map(n => ({ n, c: '#000' }))
  it('keeps the open signal while it is still chosen', () => { expect(openSignal(sel(3, 5), 5)).toBe(5) })
  it('falls back to the most recently chosen when the open one went', () => {
    expect(openSignal(sel(3, 5), 9)).toBe(3)
    expect(openSignal(sel(3, 5), null)).toBe(3)
  })
  it('has none open when no signal is chosen', () => { expect(openSignal([], 4)).toBe(null) })
})

describe('a blank value', () => {
  it('counts as no value', () => {
    expect(cleanValue('   ')).toBe('')
    expect(cleanValue(' , ')).toBe('')
    expect(cleanValue(' 10K ')).toBe('10K')
  })
  it('reads "no value in the source data" in tips and spoken text, and says why on hover', () => {
    expect(valueText('  ')).toBe('no value in the source data')
    expect(valueText('')).toBe('no value in the source data')
    expect(NO_VALUE_WHY).toBe("The source data for this board gives no value for this part. Check the marking on the part or the schematic.")
    expect(valueText('IC, PAULA 8364R7')).toBe('PAULA 8364R7')
  })
})

describe('disputeText', () => {
  const d = { nets: ['GROUND', '-LED'], disputed: [['R503', '2', '-LED', 0], ['U9', '1', 'A-1', -1]] as [string, string, string, number][] }
  it('says what the netlist and the copper each give for a pin they disagree on', () => {
    expect(disputeText(d, 'R503', '2')).toBe('The netlist says -LED, but its copper joins it to GROUND. Check on the board.')
    expect(disputeText(d, 'U9', '1')).toBe('The netlist says A-1, but its copper joins it to pins named otherwise. Check on the board.')
  })
  it('names what else the copper joins where no name wins, so the rest of the signal can still be found', () => {
    const j = { nets: [], disputed: [['R67', '1', '_STERM', -1, [['_STERM', 6, ['CN800.21', 'U150.73', 'U300.4', 'U600.36', 'U700.13', 'P652.19']], ['GROUND', 40, ['C1.2', 'C2.2', 'C3.2', 'C4.2', 'C5.2', 'C6.2', 'C7.2', 'C8.2']], ['_IOW', 1, ['P652.21']], ['', 1, ['U156.8']]]]] as Dispute[] }
    expect(disputeText(j, 'R67', '1')).toBe('The netlist says _STERM, but its copper joins it to 6 other _STERM pins (CN800.21, U150.73, U300.4, U600.36, U700.13, P652.19), 40 GROUND pins, P652.21 (_IOW) and U156.8 (no name). They cannot all be right: check on the board.')
  })
  it('is nothing for a pin they agree on', () => { expect(disputeText(d, 'R503', '1')).toBeNull(); expect(disputeText({ nets: [] }, 'R1', '1')).toBeNull() })
})

describe('what the schematic says about a disputed pin', () => {
  const base = 'The netlist says GROUND, but its copper joins it to pins named otherwise. Check on the board.'
  const one = (sheet: Dispute[5], name = 'GROUND', same = true) =>
    disputeText({ nets: [], disputed: [['U156', '9', name, -1, [], sheet]], sheet_same_revision: same }, 'U156', '9')
  it('same revision, not settled: designed so, but the copper goes elsewhere', () => {
    expect(one(['GROUND', 2, 180, 491])).toBe(base + ' The schematic (page 3) has it on GROUND: designed so, but the copper here goes elsewhere.')
  })
  it("shows the sheet's name as written, GND for the netlist's GROUND", () => {
    expect(one(['GND', 2, 180, 491])).toBe(base + ' The schematic (page 3) has it on GND: designed so, but the copper here goes elsewhere.')
  })
  it('same revision, a sheet name that is not the netlist name: never "designed so"', () => {
    expect(one(['_IOW', 2, 180, 491])).toBe(base + ' The schematic (page 3) has it on _IOW, not GROUND as the netlist says.')
  })
  it('only GND and GROUND count as the same name: STERM is not _STERM, A(1) is not A1', () => {
    expect(one(['STERM', 11, 345, 484], '_STERM')).toBe(base.replace('GROUND', '_STERM') + ' The schematic (page 12) has it on STERM, not _STERM as the netlist says.')
    expect(one(['A(1)', 2, 1, 1], 'A1')).toBe(base.replace('GROUND', 'A1') + ' The schematic (page 3) has it on A(1), not A1 as the netlist says.')
    expect(one(['_sterm', 11, 345, 484], '_STERM')).toContain('designed so')
  })
  it('the active-low marks ~X, _X and X* are one polarity, as pinouts.norm has them', () => {
    expect(one(['_STERM', 11, 345, 484], '~STERM')).toContain('designed so')
    expect(one(['~STERM', 11, 345, 484], 'STERM*')).toContain('designed so')
    expect(one(['STERM*', 11, 345, 484], '_STERM')).toContain('designed so')
    expect(one(['_STERM', 11, 345, 484], 'STERM')).toContain('not STERM as the netlist says')
  })
  it('another revision: a suggestion only', () => {
    expect(one(['GROUND', 2, 180, 491], 'GROUND', false)).toBe(base + ' The schematic, for another revision (page 3), suggests GROUND.')
  })
  it('NC: not connected', () => {
    expect(one(['NC', 2, 180, 491])).toBe(base + ' The schematic (page 3) has it not connected.')
  })
  it('says nothing more where the sheet does not know', () => {
    expect(one(['', 2, 180, 491])).toBe(base); expect(one(null)).toBe(base); expect(one(undefined)).toBe(base)
  })
  it('a settled pin: on its net from the schematic', () => {
    const d = { nets: ['GROUND', '_STERM'], parts: [['R67', '', 0, [['1', 0, 0, 1, 1, 0, 0, 0, 1], ['2', 0, 0, 1, 1, 0, 0, 0, 0]], []]],
      from_sheet: [['R67', '1', 1, 345.37, 484.5]] } as unknown as BoardData
    expect(sheetText(d, 'R67', '1')).toBe('On _STERM from the schematic (page 2), where it agrees with the copper; the netlist and copper disagreed here.')
    expect(sheetText(d, 'R67', '2')).toBeNull()
  })
})

describe('what is unknown between two parts', () => {
  it('counts pins with no known signal on either part, and says nothing when there are none', async () => {
    const { buildModel } = await import('./model'), { fixture } = await import('./fixture'), { pair } = await import('./star')
    const pad = (n: string, net: number): BoardData['parts'][number][3][number] => [n, 0, 0, 10, 10, 0, 0, 0, net]
    const m = buildModel({ ...fixture, nets: ['A'], vias: [], tracks: [], polys: [], parts: [['U1', '', 0, [pad('1', 0), pad('2', -1), pad('3', -1)], []], ['U2', '', 0, [pad('1', 0)], []]] })
    const [a, b] = m.parts
    expect(pairUnknown(m, pair(m, a, b, new Set()))).toBe('U1 has 2 pins with no known connection; whether those link the two is unknown.')
    expect(pairUnknown(m, pair(m, b, a, new Set()))).toBe('U1 has 2 pins with no known connection; whether those link the two is unknown.')
    expect(pairUnknown(m, pair(m, b, b, new Set()))).toBe('')
  })
})

describe('revisionNote', () => {
  it('says nothing for a schematic of the board\'s own revision, or none', () => {
    expect(revisionNote({ set: 'A4000_Rb', same_revision: true })).toBe(null)
    expect(revisionNote(null)).toBe(null)
    expect(revisionNote(undefined)).toBe(null)
  })
  it('gives the board\'s own note for another revision, and warns that names and numbers may differ', () => {
    expect(revisionNote({ set: 'A500_R6', same_revision: false, note: 'This schematic is the A500 Rev 6; this board is the Rev 8A.' }))
      .toBe('This schematic is the A500 Rev 6; this board is the Rev 8A. Pin names and part numbers on the sheets may differ from this board.')
  })
  it('falls back to a plain line when the board has no note', () => {
    expect(revisionNote({ set: 'X', same_revision: false }))
      .toBe('This schematic is for another revision of the board. Pin names and part numbers on the sheets may differ from this board.')
  })
})

describe('sameNetPassive', () => {
  const p = (ref: string, ...nets: number[]) => ({ ref, pads: nets.map(net => ({ net })) })
  it('finds a two-pin resistor, capacitor, inductor, ferrite, fuse or diode with both pins on one known net', () => {
    for (const r of ['R247', 'C66', 'L3', 'LF1A', 'FB402D', 'F1', 'D501', 'R180F']) expect(sameNetPassive(p(r, 4, 4)), r).toBe(4)
  })
  it('says nothing when the pins are on different nets', () => { expect(sameNetPassive(p('R1', 4, 5))).toBe(-1) })
  it('does not count an unknown or disputed pin as the same net', () => {
    expect(sameNetPassive(p('R1', -1, -1))).toBe(-1)
    expect(sameNetPassive(p('C2', -1, 3))).toBe(-1)
  })
  it('leaves out chips, connectors, packs and parts with other pin counts', () => {
    for (const r of ['U5', 'CN1', 'JP2', 'RN3', 'RP1', 'Q4', 'TP6', 'X1']) expect(sameNetPassive(p(r, 4, 4)), r).toBe(-1)
    expect(sameNetPassive(p('R1', 4, 4, 4))).toBe(-1)
    expect(sameNetPassive(p('C1', 4))).toBe(-1)
  })
})

describe('added part values', () => {
  const d = { added_values: [['U2', 'Commodore schematic A1200 Rev 2 (AmigaWiki), page 2: "U2 8374 Alice (AA Agnus)"', 'Checked against the schematic, page 3: 16 of 16 pins compared agree (16 of them signals), none differ. Package as a1200-clone U2: 84 pins, surface, 1.27 mm.']] } as unknown as BoardData
  it('says where a value this project added comes from and how it was checked', () => {
    expect(addedValue(d, 'U2')).toBe('Value added by Amiga Board View; the source data has none. From Commodore schematic A1200 Rev 2 (AmigaWiki), page 2: "U2 8374 Alice (AA Agnus)". Checked against the schematic, page 3: 16 of 16 pins compared agree (16 of them signals), none differ. Package as a1200-clone U2: 84 pins, surface, 1.27 mm.')
    expect(addedValue(d, 'U3')).toBeNull()
    expect(addedValue({} as BoardData, 'U2')).toBeNull()
  })
  it('sums them up for the board', () => {
    expect(valuesNote({ values: { count: 14, from: ['Commodore schematic A1200 Rev 2 (AmigaWiki)'] } } as unknown as BoardMeta))
      .toBe('Part values: 14 added by Amiga Board View, where the source data has none, from Commodore schematic A1200 Rev 2 (AmigaWiki). Each part says how its value was checked.')
    expect(valuesNote({ values: { count: 1, from: ['a', 'b'] } } as unknown as BoardMeta)).toBe('Part values: 1 added by Amiga Board View, where the source data has none, from a and b. Each part says how its value was checked.')
    expect(valuesNote({} as BoardMeta)).toBeNull()
  })
})

describe('sameNetText', () => {
  const tail = 'so the source data may be wrong here, or the part may be fitted as a jumper or link. Check it on the board.'
  it('names the part, its value and the net, and calls it a part, not a kind, when nothing says what it is', () => {
    expect(sameNetText('R247', '10K', 'VIDEO', 'pin')).toBe('R247 (10K) has both pins on one net, VIDEO, in this board\'s data. '
      + 'A two-pin part is not normally wired that way, ' + tail)
    expect(sameNetText('C66', '', 'unnamed net: U36 pin 7 · Net-(U36-Pad7)', 'pad'))
      .toBe('C66 has both pads on one net, unnamed net: U36 pin 7 · Net-(U36-Pad7), in this board\'s data. A two-pin part is not normally wired that way, ' + tail)
  })
  it('calls it a ferrite bead only where its reference or value says so, and says which', () => {
    const bead = 'A ferrite bead is normally fitted between two different nets, '
    expect(sameNetText('FB401A', '', 'VCC', 'pin')).toBe('FB401A has both pins on one net, VCC, in this board\'s data. Its reference (FB) marks a ferrite bead. ' + bead + tail)
    expect(sameNetText('FB302', 'Ferrite_Bead_Small', '_KBCLK', 'pin')).toBe('FB302 (Ferrite_Bead_Small) has both pins on one net, _KBCLK, in this board\'s data. '
      + 'Its reference (FB) and its value mark a ferrite bead. ' + bead + tail)
    expect(sameNetText('L3', 'ferrite bead 600R', 'GND', 'pin')).toContain('Its value marks a ferrite bead. ')
    expect(sameNetText('FB402D', 'FB', 'GND', 'pin')).toContain('Its reference (FB) and its value mark a ferrite bead. ')
  })
  it('makes no ferrite claim from other letters or values', () => {
    for (const [r, v] of [['LF1A', ''], ['L3', '10uH'], ['R1', '47'], ['D501', ''], ['F1', 'fuse']])
      expect(sameNetText(r, v, 'GND', 'pin'), r).not.toMatch(/ferrite/i)
  })
})
