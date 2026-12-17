// Turn the STEP models listed in models/models.yaml into small meshes for the 3D view: models/mesh/<id>.json.
// Build-time only (occt-import-js, LGPL, is never shipped). Each mesh is turned so z points away from the board,
// centred on its footprint (the middle of its outline seen from above) and set with the board's surface at z = 0.
// Positions are in 0.01 mm as int16, one group per colour. Run through tools/models.py.
import fs from 'node:fs'; import path from 'node:path'; import { createRequire } from 'node:module'
const R = path.dirname(path.dirname(new URL(import.meta.url).pathname))
const require = createRequire(path.join(R, 'web/package.json'))
const occt = await require('occt-import-js')()

const AX = { x: [1, 0, 0], y: [0, 1, 0], z: [0, 0, 1], '-x': [-1, 0, 0], '-y': [0, -1, 0], '-z': [0, 0, -1] }
/** A rotation taking the file's `up` axis to +z, then `turn` quarter turns about z. */
function rotation(up = 'z', turn = 0) {
  const u = AX[up]; if (!u) throw new Error('up must be one of ' + Object.keys(AX))
  // rows of the matrix: new x, new y, new z (= u)
  const z = u, x = Math.abs(u[0]) ? [0, 1, 0] : [1, 0, 0]
  const y = [z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]]
  let M = [x, y, z]
  for (let t = 0; t < ((turn % 4) + 4) % 4; t++) M = [M[1], M[0].map(v => -v), M[2]]   // (x, y) -> (y, -x)
  return (p) => M.map(r => r[0] * p[0] + r[1] * p[1] + r[2] * p[2])
}

export function convert(file, o = {}) {
  const r = occt.ReadStepFile(fs.readFileSync(file), { linearUnit: 'millimeter', linearDeflectionType: 'absolute_value', linearDeflection: o.deflection ?? 0.06, angularDeflection: o.angle ?? 0.6 })
  if (!r.success) throw new Error(file + ': could not read')
  const rot = rotation(o.up, o.turn), groups = new Map()
  for (const m of r.meshes) {
    const P = m.attributes.position.array, I = m.index.array
    // a mesh may colour its faces one by one: split it by face colour
    const faces = m.brep_faces?.length ? m.brep_faces : [{ first: 0, last: I.length / 3 - 1, color: null }]
    for (const f of faces) {
      const c = (f.color ?? m.color ?? [0.25, 0.25, 0.27]).map(v => Math.round(v * 255))
      const key = c.join(','); if (!groups.has(key)) groups.set(key, { c, p: [], i: [], at: new Map() })
      const g = groups.get(key)
      for (let t = f.first; t <= f.last; t++) for (let k = 0; k < 3; k++) {
        const v = I[t * 3 + k], q = rot([P[v * 3], P[v * 3 + 1], P[v * 3 + 2]])
        const id = q.map(n => Math.round(n * 100)).join(',')
        let j = g.at.get(id); if (j == null) { j = g.p.length / 3; g.at.set(id, j); g.p.push(...q) }
        g.i.push(j)
      }
    }
  }
  // The board surface: the lowest level with a large flat underside (a body's bottom, not the ends of its pins),
  // unless o.seat says. The middle: the middle of the pins seen from above (they go through the board), else of it all.
  const tris = [...groups.values()].flatMap(g => { const t = []; for (let i = 0; i < g.i.length; i += 3) t.push([0, 1, 2].map(k => g.p.slice(g.i[i + k] * 3, g.i[i + k] * 3 + 3))); return t })
  let lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9]
  for (const t of tris) for (const v of t) for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], v[k]); hi[k] = Math.max(hi[k], v[k]) }
  const under = new Map()   // 0.1 mm level -> area of faces facing down there
  for (const [a, b, c] of tris) {
    const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2], vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2]
    const nz = ux * vy - uy * vx, n = Math.hypot(uy * vz - uz * vy, uz * vx - ux * vz, nz)
    if (n > 0 && Math.abs(nz) / n > 0.95) { const z = Math.round((a[2] + b[2] + c[2]) / 3 * 10); under.set(z, (under.get(z) ?? 0) + Math.abs(nz) / 2) }
  }
  const plan = (hi[0] - lo[0]) * (hi[1] - lo[1]), floor = [...under.entries()].filter(([, A]) => A > 0.15 * plan).map(([z]) => z / 10).sort((x, y) => x - y)[0]
  const cz = o.seat ?? (floor != null && floor < -0.5 ? floor : 0)
  let pl = [1e9, 1e9], ph = [-1e9, -1e9]
  for (const t of tris) for (const v of t) if (v[2] < cz - 0.4) for (let k = 0; k < 2; k++) { pl[k] = Math.min(pl[k], v[k]); ph[k] = Math.max(ph[k], v[k]) }
  const pins = ph[0] > pl[0]
  const cx = o.cx ?? (pins ? (pl[0] + ph[0]) / 2 : (lo[0] + hi[0]) / 2), cy = o.cy ?? (pins ? (pl[1] + ph[1]) / 2 : (lo[1] + hi[1]) / 2)
  // bb: the whole model; pins: the plan size of what goes through the board (or of it all), to match a footprint's pads
  const out = { bb: [lo[0] - cx, lo[1] - cy, lo[2] - cz, hi[0] - cx, hi[1] - cy, hi[2] - cz].map(v => Math.round(v * 100)),
    pins: (pins ? [ph[0] - pl[0], ph[1] - pl[1]] : [hi[0] - lo[0], hi[1] - lo[1]]).map(v => Math.round(v * 100)), groups: [] }
  for (const g of groups.values()) {
    const q = new Int16Array(g.p.length)
    for (let i = 0; i < g.p.length; i += 3) { q[i] = Math.round((g.p[i] - cx) * 100); q[i + 1] = Math.round((g.p[i + 1] - cy) * 100); q[i + 2] = Math.round((g.p[i + 2] - cz) * 100) }
    const big = g.p.length / 3 > 65535, ix = big ? new Uint32Array(g.i) : new Uint16Array(g.i)
    out.groups.push({ c: g.c, p: Buffer.from(q.buffer).toString('base64'), i: Buffer.from(ix.buffer).toString('base64'), i32: big || undefined })
  }
  return out
}

const args = process.argv.slice(2), all = args[0] === '--all'
const list = JSON.parse(fs.readFileSync(0, 'utf8'))   // models/models.yaml as JSON, from tools/models.py
if (all) {   // every STEP file, as it comes, for looking at (never into the repo)
  const outdir = args[1]; fs.mkdirSync(outdir, { recursive: true })
  for (const set of ['a1200', 'a4000cr']) for (const f of fs.readdirSync(path.join(R, 'sources/kavanoz3d', set, '3Dmodels'))) {
    const id = f.replace(/\.(stp|step)$/i, '')
    if (fs.existsSync(path.join(outdir, id + '.json'))) continue
    const o = Object.values(list).find(m => m.file.endsWith('/' + f)) ?? {}
    fs.writeFileSync(path.join(outdir, id + '.json'), JSON.stringify(convert(path.join(R, 'sources/kavanoz3d', set, '3Dmodels', f), o)))
  }
} else {
  const dir = path.join(R, 'models/mesh'); fs.mkdirSync(dir, { recursive: true })
  for (const [id, m] of Object.entries(list)) {
    if (args.length && !args.includes(id)) continue
    const out = convert(path.join(R, 'sources/kavanoz3d', m.file.replace('/', '/3Dmodels/')), m)
    const s = JSON.stringify(out); fs.writeFileSync(path.join(dir, id + '.json'), s)
    console.log(id.padEnd(16), String(Math.round(s.length / 1000)).padStart(5), 'kB', 'bb', out.bb.map(v => v / 100).join(' '), 'pins', out.pins.map(v => v / 100).join('x'), out.groups.length, 'colours')
  }
}
