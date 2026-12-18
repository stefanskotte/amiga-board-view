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

/** EasyEDA's model turn (degrees about x, y, z), as easyeda2kicad hands it to KiCad: x first, then y, then z.
 *  conv '-' turns the other way, for the check against the outline EasyEDA drew (tools/lcsc.py). */
export function eulerXYZ(deg, conv = '+') {
  const s = conv === '-' ? -1 : 1, [a, b, c] = deg.map(d => s * d * Math.PI / 180)
  const rx = p => [p[0], p[1] * Math.cos(a) - p[2] * Math.sin(a), p[1] * Math.sin(a) + p[2] * Math.cos(a)]
  const ry = p => [p[0] * Math.cos(b) + p[2] * Math.sin(b), p[1], -p[0] * Math.sin(b) + p[2] * Math.cos(b)]
  const rz = p => [p[0] * Math.cos(c) - p[1] * Math.sin(c), p[0] * Math.sin(c) + p[1] * Math.cos(c), p[2]]
  return p => rz(ry(rx(p)))
}

/** EasyEDA's OBJ (its own materials inline): meshes like occt's. */
export function readObj(text) {
  const mats = {}, V = [], meshes = []; let cur = null, mat = null
  for (const m of text.matchAll(/newmtl\s+(\S+)([\s\S]*?)endmtl/g)) { const kd = /\bKd\s+([\d.eE+-]+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)/.exec(m[2]); if (kd) mats[m[1]] = kd.slice(1, 4).map(Number) }
  for (const line of text.split('\n')) {
    const t = line.trim().split(/\s+/)
    if (t[0] === 'v') V.push([+t[1], +t[2], +t[3]])   // the same axes as its STEP file (z up), only moved
    else if (t[0] === 'usemtl') { mat = t[1]; cur = { color: mats[mat] ?? null, p: [], i: [] }; meshes.push(cur) }
    else if (t[0] === 'f' && cur) {
      const f = t.slice(1).map(x => parseInt(x.split('/')[0], 10)).map(k => k < 0 ? V.length + k : k - 1)
      for (let k = 1; k + 1 < f.length; k++) for (const j of [f[0], f[k], f[k + 1]]) { cur.i.push(cur.p.length / 3); cur.p.push(...V[j]) }
    }
  }
  return { success: true, meshes: meshes.filter(m => m.i.length).map(m => ({ color: m.color, attributes: { position: { array: m.p } }, index: { array: m.i } })) }
}

export function convert(file, o = {}) {
  const r = /\.obj$/i.test(file) ? readObj(fs.readFileSync(file, 'utf8'))
    : occt.ReadStepFile(fs.readFileSync(file), { linearUnit: 'millimeter', linearDeflectionType: 'absolute_value', linearDeflection: o.deflection ?? 0.06, angularDeflection: o.angle ?? 0.6 })
  if (!r.success) throw new Error(file + ': could not read')
  const rot = o.rot ? eulerXYZ(o.rot, o.conv) : rotation(o.up, o.turn), groups = new Map()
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
  // an EasyEDA model sits as its footprint says: its bottom at o.z above the board (below it for pins), its plan box centred
  const cz = o.z != null ? lo[2] - o.z : o.seat ?? (floor != null && floor < -0.5 ? floor : 0)
  if (o.z != null) { o.cx ??= (lo[0] + hi[0]) / 2; o.cy ??= (lo[1] + hi[1]) / 2 }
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

/** How well a mesh's plan view covers rings (mm, y up, about the mesh's 0): intersection over union on a 0.05 mm grid. */
export function planMatch(out, rings) {
  const tris = []
  for (const g of out.groups) {
    const A = Buffer.from(g.p, 'base64'), P = new Int16Array(A.buffer, A.byteOffset, A.length / 2), B = Buffer.from(g.i, 'base64'), I = g.i32 ? new Uint32Array(B.buffer, B.byteOffset, B.length / 4) : new Uint16Array(B.buffer, B.byteOffset, B.length / 2)
    for (let t = 0; t < I.length; t += 3) tris.push([0, 1, 2].map(k => [P[I[t + k] * 3] / 100, P[I[t + k] * 3 + 1] / 100]))
  }
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
  for (const v of [...tris.flat(), ...rings.flat()]) { x0 = Math.min(x0, v[0]); y0 = Math.min(y0, v[1]); x1 = Math.max(x1, v[0]); y1 = Math.max(y1, v[1]) }
  const st = Math.max(0.05, (x1 - x0) / 400, (y1 - y0) / 400)
  const W = Math.ceil((x1 - x0) / st) + 1, H = Math.ceil((y1 - y0) / st) + 1, a = new Uint8Array(W * H), b = new Uint8Array(W * H)
  const inTri = (px, py, [p, q, r]) => { const d = (u, v, w) => (u[0] - w[0]) * (v[1] - w[1]) - (v[0] - w[0]) * (u[1] - w[1]); const P = [px, py], s1 = d(P, p, q), s2 = d(P, q, r), s3 = d(P, r, p); return !((s1 < 0 || s2 < 0 || s3 < 0) && (s1 > 0 || s2 > 0 || s3 > 0)) }
  for (const t of tris) {
    const lx = Math.max(0, Math.floor((Math.min(t[0][0], t[1][0], t[2][0]) - x0) / st)), hx = Math.min(W - 1, Math.ceil((Math.max(t[0][0], t[1][0], t[2][0]) - x0) / st))
    const ly = Math.max(0, Math.floor((Math.min(t[0][1], t[1][1], t[2][1]) - y0) / st)), hy = Math.min(H - 1, Math.ceil((Math.max(t[0][1], t[1][1], t[2][1]) - y0) / st))
    for (let j = ly; j <= hy; j++) for (let i = lx; i <= hx; i++) if (!a[j * W + i] && inTri(x0 + i * st, y0 + j * st, t)) a[j * W + i] = 1
  }
  for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) {   // even-odd over every ring
    const px = x0 + i * st, py = y0 + j * st; let n = 0
    for (const r of rings) for (let k = 0, m = r.length - 1; k < r.length; m = k++) { const [xa, ya] = r[k], [xb, yb] = r[m]; if ((ya > py) !== (yb > py) && px < (xb - xa) * (py - ya) / (yb - ya) + xa) n++ }
    b[j * W + i] = n & 1
  }
  let both = 0, either = 0; for (let k = 0; k < W * H; k++) { both += a[k] & b[k]; either += a[k] | b[k] }
  return either ? both / either : 0
}

const args = process.argv.slice(2), all = args[0] === '--all'
if (args[0] === '--lcsc') {   // tools/lcsc.py: for each model, the turn whose plan view matches EasyEDA's outline, and its mesh
  const jobs = JSON.parse(fs.readFileSync(0, 'utf8')), dir = path.join(R, 'models/mesh'), rep = {}
  for (const j of jobs) {
    let best = null
    for (const conv of ['+', '-']) {
      let out; try { out = convert(path.join(R, 'sources', j.file), { rot: j.rot, conv, z: j.z, deflection: j.deflection ?? 0.1, angle: 0.8 }) } catch (e) { rep[j.id] = { error: String(e.message ?? e) }; break }
      const m = j.outline.length ? planMatch(out, j.outline) : null
      rep[j.id] = { ...(rep[j.id] ?? {}), ['match' + conv]: m }
      if (!best || (m ?? 0) > (best.m ?? 0) + 0.02) best = { conv, out, m }
      if (j.rot.every(v => v % 180 === 0)) break   // half turns or none: both ways are the same
    }
    if (!best || rep[j.id].error) continue
    rep[j.id].conv = best.conv; rep[j.id].match = best.m
    const s = JSON.stringify(best.out); rep[j.id].bytes = s.length; rep[j.id].bb = best.out.bb
    if (j.write) fs.writeFileSync(path.join(dir, j.id + '.json'), s)
  }
  console.log(JSON.stringify(rep)); process.exit(0)
}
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
    const out = convert(m.file.startsWith('lcsc3d/') ? path.join(R, 'sources', m.file) : path.join(R, 'sources/kavanoz3d', m.file.replace('/', '/3Dmodels/')), { ...m, deflection: m.deflection ?? (m.rot ? 0.1 : undefined), angle: m.rot ? 0.8 : undefined })
    const s = JSON.stringify(out); fs.writeFileSync(path.join(dir, id + '.json'), s)
    console.log(id.padEnd(16), String(Math.round(s.length / 1000)).padStart(5), 'kB', 'bb', out.bb.map(v => v / 100).join(' '), 'pins', out.pins.map(v => v / 100).join('x'), out.groups.length, 'colours')
  }
}
