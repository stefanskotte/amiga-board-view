import type { BoardData } from './types'

/** A tiny hand-made board for tests: 50 x 40 mm. */
export const fixture: BoardData = {
  format: 1, id: 'fx',
  nets: ['GND', 'A1', 'B2'],
  parts: [
    ['U1', '74F74', 0, [
      ['1', 1000, 1000, 200, 100, 0, 0, 0, 1],    // top SMD, net A1
      ['2', 1400, 1000, 200, 100, 90, 1, 0, 2],   // top SMD rotated 90 degrees: 100 wide, 200 tall
      ['3', 1800, 1000, 150, 150, 0, 1, 2, 0],    // through-hole, GND
    ], [[900, 900, 1900, 900]]],
    ['R5', '10K', 1, [
      ['1', 3000, 3000, 200, 200, 0, 0, 1, 1],    // bottom SMD, net A1
      ['2', 3400, 3000, 200, 200, 0, 0, 1, -1],   // bottom SMD, not connected
    ], [], [3000, 2950, 3400, 2950, 3400, 3050, 60, 'chip']],
    ['CU1', '100nF', 0, [['1', 4000, 500, 100, 100, 0, 0, 0, 0]], []],
  ],
  vias: [[2000, 2000, 60, 2]],
  tracks: [[1, [1000, 1000, 3000, 1000, 50], [3000, 1200, 3000, 3000, 50], [], []]],
  polys: [],
  outline: [[0, 0, 5000, 0, 5000, 4000, 0, 4000, 0, 0]],
}
