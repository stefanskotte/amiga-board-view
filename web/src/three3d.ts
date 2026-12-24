import * as THREE from 'three'
import { pal, setPalette, type Palette } from './theme'
import { onSheet } from './pcb'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { arcControl, arcEnd, boardRings, boxOf, closes, copperLayers, faceUV, meshArrays, modelPose, stackZ } from './board3d'
import { edgeFingers, shapeOf, type Prim } from './packages'
import { unit } from './pieces'
import { crash, modelBlock, park, step, type Block, type Ship } from './flight'
import { hitPad, hitTrack } from './hit'
import { layerOn } from './copper'
import type { Model, PadM, PartM } from './model'
import { paint, paintLayer, type DrawState } from './render'
import { centre } from './star'
import { Viewport, WheelSort, homeward } from './view'

/** What the 3D view needs from the app. It shares the 2D view's state: the same signals, open part and star. */
export interface Host3D {
  /** The colours in use (theme.ts): this script has its own copy of that module. */
  palette(): Palette
  state(): DrawState
  part(): PartM | null
  /** A click or tap on a pad, with the screen point for a card. */
  pad(h: PadM, p: [number, number], touch: boolean): void
  /** A click or tap is about to act (before pad, part or net): true takes it (a double-click, a long-press). */
  click?(p: [number, number], touch: boolean): boolean
  /** After each frame is drawn: the note flags go on top (notesui.ts). */
  after?(): void
  /** A click or tap on a part's body. */
  openPart(o: PartM): void
  /** A click (click true) or hover on a trace or via of a signal, away from pads. */
  net(n: number, p: [number, number], click: boolean): void
  /** The pointer is over a pad, a part or nothing (null): show or hide the tooltip. */
  hover(h: PadM | PartM | null, p: [number, number]): void
  say(t: string): void
  /** The graphics memory was lost (a phone under pressure): go back to 2D. */
  lost(): void
  /** A flight's status line for the top bar, or null when it lands. */
  fly?(t: string | null): void
}

/** Body colours by class, roughly what the parts look like. */
const CLS: Record<string, number> = {
  ic: 0x2a2d33, socket: 0x3b3f46, chip: 0x4a3c30, axial: 0xc8b38a, radial: 0x2f5fa6, film: 0xb5473a,
  conn: 0xd8d2c4, xtal: 0xb9bdc5, to92: 0x25272b, sip: 0xd9cfae, other: 0x7a8592,
}
const MM = 100   // board units (0.01 mm) per millimetre
const METAL = 0xc3c7cd, MARK = 0xe6e6e6
/** One instanced mesh per kind of piece; each instance knows its part, its own colour and what it is. */
interface Pieces { m: THREE.InstancedMesh; parts: PartM[]; base: THREE.Color[]; role: Prim['role'][]; mats?: THREE.Matrix4[] }
const NOWHERE = new THREE.Matrix4().makeScale(0, 0, 0)   // an instance hidden: nothing to draw or to click

type Tween = { key: string; from: number; to: number; t0: number; set(v: number): void }
const LAYER: Record<number, string> = { 0: 'Top copper', 2: 'Inner layer 1', 3: 'Inner layer 2', 1: 'Bottom copper' }

export class View3D {
  readonly ok: boolean
  open = false
  /** The side facing up: 0 top, 1 bottom (the board turned over, as in 2D). */
  side: 0 | 1 = 0
  /** Quarter turns about the vertical axis. */
  turn = 0
  showParts = true
  private arcEnds: number[][][] = []   // [[from xyz], [to xyz]] per arc, for the browser checks
  /** How far the layers are pulled apart, 0..1 (Task 4). */
  spread = 0
  frames = 0
  ring = false
  private r!: THREE.WebGLRenderer
  private scene = new THREE.Scene()
  private cam = new THREE.PerspectiveCamera(40, 1, 1, 20000)
  private ctl!: OrbitControls; private moved = false; private dragging = false
  private wsort = new WheelSort()   // trackpad or mouse, decided once per gesture
  private gTurn = new THREE.Group(); private gFlip = new THREE.Group(); private bg = new THREE.Group()
  private model: Model | null = null
  private T = 160   // thickness, board units
  private faces: THREE.Mesh[] = []; private tex: { c: HTMLCanvasElement; v: Viewport; t: THREE.CanvasTexture }[] = []
  private pieces: Pieces[] = []; private boxParts: PartM[] = []; private modelled = 0
  /** The parts left shown while a pair hides the others ('' none hidden). */
  private only = ''
  /** Parts drawn as their package (packages.ts) rather than a box, by kind, for the tests. */
  private shaped: Record<string, number> = {}
  private arcs = new THREE.Group()
  private slab: THREE.Mesh | null = null
  /** The stack-up: one see-through sheet per copper layer, made the first time the layers are pulled apart. */
  private sheets: { L: number; has: boolean; v: Viewport; m: THREE.Mesh; c: HTMLCanvasElement; t: THREE.CanvasTexture }[] | null = null
  private sheetsPainted = ''; private posts = new THREE.Group()
  /** Part references floating over the boxes, made the first time Labels is on. */
  private labels: THREE.Group | null = null; private atlas: THREE.CanvasTexture | null = null
  /** Where the quarter turns are heading (radians), so quick presses add up instead of stopping halfway. */
  private turnTo = 0
  private painted = ''; private raf = 0; private tweens: Tween[] = []
  private size = 0   // the board's longest side, mm
  W = 0; H = 0
  /** The Easter egg: a small ship parked on the board; a click on it takes off (flight.ts). */
  private ship: THREE.Group | null = null; private parked: Ship | null = null; private blocks: Block[] = []
  private fly: { s: Ship; keys: Set<string>; drag: [number, number] | null; pull: [number, number]; dist: number; boom: number; hit: string | null; last: number; said: number; audio: { ctx: AudioContext; osc: OscillatorNode; gain: GainNode } | null } | null = null
  private crashes = 0

  constructor(private h: Host3D, readonly canvas: HTMLCanvasElement) {
    let r: THREE.WebGLRenderer | null = null
    try { r = new THREE.WebGLRenderer({ canvas, antialias: true }) } catch { r = null }
    this.ok = !!r
    if (!r) return
    this.r = r; r.setClearColor(0x14171c)
    this.scene.add(this.gTurn); this.gTurn.add(this.gFlip); this.gFlip.add(this.bg)
    this.bg.rotation.x = Math.PI / 2; this.bg.scale.setScalar(1 / MM)   // board units, z down from the top face
    this.bg.add(this.arcs); this.bg.add(this.posts)
    this.scene.add(new THREE.AmbientLight(0xffffff, 1.6))
    const sun = new THREE.DirectionalLight(0xffffff, 1.6); sun.position.set(0.3, 1, 0.6); this.cam.add(sun); this.scene.add(this.cam)   // light from the viewer, so either side is lit
    // an orbit: the board stays upright and a drag turns it about the spot looked at; it stops at straight above and
    // below (Flip shows the other face). A trackball turned on past the poles but felt loose and rolled the view.
    this.ctl = new OrbitControls(this.cam, canvas)
    this.ctl.enableDamping = true; this.ctl.dampingFactor = 0.15; this.ctl.rotateSpeed = 0.9
    // right and middle drags are ours (panBy), as the swipe: the board moves under the pointer, no zoom and no glide after
    this.ctl.mouseButtons = { LEFT: THREE.MOUSE.ROTATE, MIDDLE: -1 as THREE.MOUSE, RIGHT: -1 as THREE.MOUSE }
    this.ctl.enableZoom = false   // the wheel is ours (WheelSort): on a trackpad two fingers move the board and a pinch zooms
    // the controls move the camera only in update(), so frames run while a drag lasts and while it glides to a stop
    this.ctl.addEventListener('change', () => { this.moved = true; this.draw() })
    this.ctl.addEventListener('start', () => { this.dragging = true; this.draw() })
    this.ctl.addEventListener('end', () => { this.dragging = false; this.draw() })
    canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); this.h.lost() })
    this.input()
  }

  setOpen(on: boolean) { if (!on) this.land(true); this.open = on; this.canvas.hidden = !on; if (on) { this.resize(); this.update(); this.draw() } }
  resize() {
    if (!this.ok) return
    const b = this.canvas.parentElement!.getBoundingClientRect(); if (!b.width) return
    this.W = b.width; this.H = b.height
    this.r.setPixelRatio(devicePixelRatio || 1); this.r.setSize(b.width, b.height, false)
    this.cam.aspect = b.width / b.height; this.cam.updateProjectionMatrix(); this.draw()
  }

  /** Build the board: the outline as a 1.6 mm slab, a copper picture on each face, a box per part. */
  useBoard(m: Model) {
    if (!this.ok || m === this.model) return
    setPalette(this.h.palette())
    this.model = m; this.painted = ''
    for (const o of [...this.bg.children]) if (o !== this.arcs && o !== this.posts) { this.bg.remove(o); dispose(o) }
    for (const t of this.tex) t.t.dispose()
    this.dropSheets(); this.dropLabels()
    this.faces = []; this.tex = []; this.pieces = []; this.only = ''
    const q = m.box, mx = (q[0] + q[2]) / 2, my = (q[1] + q[3]) / 2
    this.size = Math.max(q[2] - q[0], q[3] - q[1]) / MM
    this.bg.position.set(-mx / MM, 0, -my / MM)
    // the outline: the largest closed ring, with the rings inside it as holes; the bounding box when nothing closes
    const [outer, ...holes] = boardRings(m.data.outline, q); this.ring = closes(m.data.outline, q)
    const shape = new THREE.Shape(pts(outer)); for (const h of holes) shape.holes.push(new THREE.Path(pts(h)))
    const T = this.T
    const slab = new THREE.Mesh(new THREE.ExtrudeGeometry(shape, { depth: T, bevelEnabled: false, curveSegments: 1 }),
      [new THREE.MeshBasicMaterial({ visible: false }), new THREE.MeshLambertMaterial({ color: pal.mask })])
    slab.position.z = -T / 2; this.bg.add(slab); this.slab = slab
    // the faces: paint() of each side into a texture
    const small = matchMedia('(pointer: coarse), (max-width: 760px)').matches   // phones: less graphics memory
    const maxT = Math.min(small ? 2048 : 4096, this.r.capabilities.maxTextureSize), w = q[2] - q[0], hh = q[3] - q[1], k = maxT / Math.max(w, hh)
    for (const side of [0, 1] as const) {
      const c = document.createElement('canvas'); c.width = Math.round(w * k); c.height = Math.round(hh * k)
      const v = new Viewport(); v.W = c.width; v.H = c.height; v.setSide(side); v.fit(q, 1)
      const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = this.r.capabilities.getMaxAnisotropy()
      const g = new THREE.ShapeGeometry(shape), p = g.attributes.position, uv = g.attributes.uv
      for (let i = 0; i < p.count; i++) uv.setXY(i, ...faceUV(v, p.getX(i), p.getY(i)))
      const f = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ map: t, side: THREE.DoubleSide }))
      f.position.z = side ? T / 2 + 2 : -T / 2 - 2; f.userData.side = side
      this.bg.add(f); this.faces.push(f); this.tex.push({ c, v, t })
    }
    // the parts
    // the parts: a package's shape where the package is certain, a box of the estimated height otherwise
    // and 3D models (data `models`), in place of a part's box; one lifted onto a socket model keeps its own shape on top
    const placed = new Map((m.data.models ?? []).filter(x => m.data.meshes?.[x[1]]).map(x => [x[0], x]))
    // a card's edge fingers are part of the board: no box stands on them
    const ps = m.parts.filter(o => (boxOf(o.body) !== null && !edgeFingers(o.pads)) || placed.has(o.ref)), by = new Map<Prim['s'], { o: PartM; p: Prim }[]>()
    this.shaped = {}; this.modelled = 0
    for (const o of ps) {
      const pl = placed.get(o.ref)
      if (pl) { this.modelled++; if (!pl[5]) continue }
      const b = boxOf(o.body); if (!b) continue
      const sh = b.kind ? shapeOf(b.kind, o.pads, b, { pin1: m.pin === 'pin' }) : null
      if (sh) this.shaped[b.kind!] = (this.shaped[b.kind!] ?? 0) + 1
      for (const p of sh ?? [{ s: 'box', role: 'body', x: b.cx, y: b.cy, z0: 0, z1: b.h, w: Math.max(b.w, 10), l: Math.max(b.l, 10), a: b.a } as Prim]) {
        const q = pl ? { ...p, z0: p.z0 + pl[5], z1: p.z1 + pl[5] } : p
        if (!by.has(q.s)) by.set(q.s, []); by.get(q.s)!.push({ o, p: q })
      }
    }
    const M = new THREE.Matrix4(), R = new THREE.Matrix4(), S = new THREE.Matrix4()
    // leads and marks apart from bodies: a click on a lead goes through to the pad under it, as on the flat board
    const split = new Map<string, { o: PartM; p: Prim }[]>()
    for (const [s, list] of by) for (const x of list) { const k = s + (x.p.role === 'body' || x.p.pick ? '' : ':leads'); if (!split.has(k)) split.set(k, []); split.get(k)!.push(x) }
    for (const [key, list] of split) {
      const s = key.split(':')[0] as Prim['s'], im = new THREE.InstancedMesh(unit(s), new THREE.MeshLambertMaterial(), list.length), pc: Pieces = { m: im, parts: [], base: [], role: [] }
      list.forEach(({ o, p }, i) => {
        const h = Math.max(p.z1 - p.z0, 1), z = (T / 2 + (p.z0 + p.z1) / 2) * (o.side ? 1 : -1)
        M.makeTranslation(p.x, p.y, z).multiply(R.makeRotationZ(p.a)).multiply(S.makeScale(p.w, s === 'box' || s === 'rod' ? p.l : p.w, s === 'rod' ? p.l : h))
        const c = new THREE.Color(p.role === 'metal' ? METAL : p.role === 'mark' ? MARK : p.c ?? CLS[boxOf(o.body)!.cls] ?? CLS.other)
        im.setMatrixAt(i, M); im.setColorAt(i, c); pc.parts.push(o); pc.base.push(c); pc.role.push(p.role)
      })
      im.visible = this.showParts; im.userData.leads = key.endsWith(':leads'); this.bg.add(im); this.pieces.push(pc)
    }
    // each model's colours as instanced meshes; the colour with the most of the model is its body, the rest keep theirs
    const users = new Map<string, PartM[]>()
    for (const o of ps) { const pl = placed.get(o.ref); if (pl) { if (!users.has(pl[1])) users.set(pl[1], []); users.get(pl[1])!.push(o) } }
    for (const [id, os] of users) {
      const md = m.data.meshes![id], groups = md.groups.map(meshArrays), most = groups.reduce((k, g, i) => g.idx.length > groups[k].idx.length ? i : k, 0)
      groups.forEach((g, gi) => {
        const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(g.pos, 3)); geo.setIndex(new THREE.BufferAttribute(g.idx, 1))
        const im = new THREE.InstancedMesh(geo, new THREE.MeshLambertMaterial({ side: THREE.DoubleSide, flatShading: true }), os.length), pc: Pieces = { m: im, parts: [], base: [], role: [] }
        const col = new THREE.Color().setRGB(md.groups[gi].c[0] / 255, md.groups[gi].c[1] / 255, md.groups[gi].c[2] / 255, THREE.SRGBColorSpace)
        os.forEach((o, i) => {
          const pl = placed.get(o.ref)!, q = modelPose(pl[2], pl[3], pl[4], o.side, T)
          M.makeTranslation(q.x, q.y, q.z).multiply(R.makeRotationZ(q.a)).multiply(S.makeScale(q.sx, q.sy, q.sz))
          im.setMatrixAt(i, M); im.setColorAt(i, col); pc.parts.push(o); pc.base.push(col.clone()); pc.role.push(gi === most ? 'body' : 'metal')
        })
        im.visible = this.showParts; im.userData.model = id; this.bg.add(im); this.pieces.push(pc)
      })
    }
    this.boxParts = ps; this.applyOpacity()
    this.land(true)
    this.blocks = ps.filter(o => o.side === 0).flatMap(o => {
      const pl = placed.get(o.ref), b = boxOf(o.body)
      if (pl) { const md = m.data.meshes![pl[1]], k = modelBlock(o.ref, o.val, pl[2], pl[3], pl[4], md.bb); return [pl[5] && b ? { ...k, h: Math.max(k.h, pl[5] + b.h) } : k] }
      return b ? [{ ref: o.ref, val: o.val, cx: b.cx, cy: b.cy, w: b.w, l: b.l, a: b.a, h: b.h }] : []
    })
    this.ship = null; this.parked = null
    this.parkShip()   // the Easter egg is parked on every board load (Stefan, 21 December 2026: "make it show up every time")
    this.reset(true); this.update()
  }

  /** The highlights changed: repaint the faces (only when what they show changed), recolour parts, redraw the star. */
  update() { this.dirty = true; this.draw() }
  private dirty = false
  private coloured: Palette | null = null
  /** Boxes drawn in the build highlight colour, for the tests. */
  private built = 0
  private refresh() {
    if (!this.ok || !this.model || !this.open) return
    setPalette(this.h.palette())
    if (pal !== this.coloured) {   // another theme or other board colours: the background, the board's edge and every picture
      this.coloured = pal; this.painted = this.sheetsPainted = ''; this.r.setClearColor(pal.bg)
      ;((this.slab!.material as THREE.Material[])[1] as THREE.MeshLambertMaterial).color.set(pal.mask)
    }
    const s = this.h.state(), key = JSON.stringify([s.sel, s.pair?.nets, s.pair?.view, s.thru?.nets, s.thru?.via.map(x => x.part.ref), s.shared?.map(o => o.ref), s.layers.pour, s.layers.silk, s.layers.screen, s.layers.exposed, s.layers.marks, s.layers.op, s.layers.copper])
    if (key !== this.painted) {
      this.painted = key
      const st: DrawState = { layers: { other: false, inner: false, pour: s.layers.pour, silk: s.layers.silk, labels: false, screen: s.layers.screen, exposed: s.layers.exposed, marks: s.layers.marks, op: s.layers.op, copper: s.layers.copper }, sel: s.sel, pair: s.pair, thru: s.thru, shared: s.shared, hover: null, flash: null, star: null }
      for (const t of this.tex) { paint(t.c.getContext('2d')!, this.model, t.v, st, 1); t.t.needsUpdate = true }
    }
    const part = this.h.part(), dests = new Map((s.star?.s.dests ?? []).map(d => [d.part, d]))
    if (this.pieces.length) {
      const c = new THREE.Color(), b = s.build, bg = new THREE.Color(pal.bg), white = new THREE.Color(0xffffff)
      this.built = b?.refs ? this.boxParts.filter(o => b.refs!.has(o.ref) && !b.placed.has(o.ref)).length : 0
      for (const pc of this.pieces) {
        pc.parts.forEach((o, i) => {
          c.copy(pc.base[i])
          if (pc.role[i] !== 'body') { if (b?.refs && !b.refs.has(o.ref)) c.lerp(bg, 0.8) }   // leads and marks keep their colour, faded with their part
          else {
            if (o === part) c.set(pal.hot)
            if (dests.has(o)) c.lerp(white, o === s.star?.hot ? 0.9 : 0.55)
            if (b?.refs) {   // build mode: the open group in the highlight colour, placed parts grey, the rest faded
              if (!b.refs.has(o.ref)) c.lerp(bg, 0.8)
              else if (b.placed.has(o.ref)) c.set(pal.noteOther)
              else c.set(o.ref === b.chosen ? pal.hot : pal.sel[0])
            } else if (b?.placed.has(o.ref)) c.set(pal.noteOther)
          }
          pc.m.setColorAt(i, c)
        })
        pc.m.instanceColor!.needsUpdate = true; pc.m.visible = this.showParts && this.spread === 0
      }
    }
    this.hideOthers(s)
    this.drawStar()
    this.stack(s)
    if (s.layers.labels && this.spread === 0 && !this.labels && this.boxParts.length) this.makeLabels()
    if (this.labels) {
      this.labels.visible = s.layers.labels && this.spread === 0 && this.showParts
      const keep = s.pair?.view ? s.pair.parts : null; this.labels.children.forEach((sp, i) => { sp.visible = !keep || keep.includes(this.boxParts[i]) })
    }
  }
  /** A pair's views but the first: only the two parts' boxes and models stand on the board. */
  private hideOthers(s: DrawState) {
    const keep = s.pair?.view ? s.pair.parts : null, k = keep ? keep.map(o => o.ref).join() : ''
    if (k === this.only) return
    this.only = k
    for (const pc of this.pieces) {
      pc.mats ??= pc.parts.map((_, i) => { const M = new THREE.Matrix4(); pc.m.getMatrixAt(i, M); return M })
      pc.parts.forEach((o, i) => pc.m.setMatrixAt(i, keep && !keep.includes(o) ? NOWHERE : pc.mats![i]))
      pc.m.instanceMatrix.needsUpdate = true; pc.m.computeBoundingSphere()
    }
  }
  /** Pull the copper layers apart (0 together .. 1 fully apart). */
  setSpread(v: number) { this.spread = Math.max(0, Math.min(1, v)); this.update() }
  private stack(s: DrawState) {
    const apart = this.spread > 0, m = this.model!
    if (this.slab) this.slab.visible = !apart
    for (const f of this.faces) f.visible = !apart
    for (const pc of this.pieces) pc.m.visible = this.showParts && !apart
    if (this.ship) this.ship.visible = this.showParts && !apart && (this.side === 0 || !!this.fly)
    this.arcs.visible = !apart; this.posts.visible = apart
    if (!apart) { this.dropSheets(); return }
    if (!this.sheets) {
      const top = this.tex[0], g = this.faces[0].geometry, v = new Viewport()
      v.W = Math.round(top.c.width / 2); v.H = Math.round(top.c.height / 2); v.fit(m.box, 1)   // half the faces' size: there are up to four
      this.sheets = copperLayers(m.data).map(([L, has], i) => {
        const c = document.createElement('canvas'); c.width = v.W; c.height = v.H
        const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = this.r.capabilities.getMaxAnisotropy()
        const mesh = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ map: t, side: THREE.DoubleSide, transparent: true, depthWrite: false }))
        mesh.renderOrder = i; mesh.userData.side = L < 2 ? L : -1; this.bg.add(mesh)
        return { L, has, v, m: mesh, c, t }
      })
    }
    const sel = [...(s.pair?.nets ?? []).filter(x => !s.sel.some(y => y.n === x.n)), ...s.sel], key = JSON.stringify(sel)   // a pair's signals too, under the followed ones
    if (key !== this.sheetsPainted) {
      this.sheetsPainted = key
      for (const x of this.sheets) {
        paintLayer(x.c.getContext('2d')!, m, x.v, x.L, x.has ? sel : [], LAYER[x.L] + (x.has ? '' : ': not in the source data'), x.has)
        x.t.needsUpdate = true
      }
    }
    const z = stackZ(this.sheets.length, this.spread, this.T)   // a hidden layer keeps its place, so the others do not move
    this.sheets.forEach((x, i) => { x.m.visible = layerOn(s.layers.copper, x.L); x.m.position.z = z[i] })
    // the chosen signals' vias and through-hole pins, as posts through the stack, from the first sheet shown to the last
    for (const o of [...this.posts.children]) { this.posts.remove(o); dispose(o) }
    const zs = z.filter((_, i) => this.sheets![i].m.visible)
    for (const sel of zs.length ? s.sel : []) {
      const pts: number[] = [], add = (x: number, y: number) => pts.push(x, y, zs[0], x, y, zs[zs.length - 1])
      for (const v of m.nets[sel.n].vias) add(v[0], v[1])
      for (const d of m.nets[sel.n].pins) if (d.L === 2) add(d.x, d.y)
      if (!pts.length) continue
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3))
      this.posts.add(new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: onSheet(sel.c, pal) })))
    }
  }
  /** For the browser tests: the background, the board's edge, and the commonest colour on the top face's picture. */
  colours() {
    if (!this.slab || !this.tex.length) return null
    const c = this.tex[0].c, d = c.getContext('2d')!.getImageData(0, 0, c.width, c.height).data, n = new Map<number, number>()
    for (let i = 0; i < d.length; i += 64) { const k = d[i] << 16 | d[i + 1] << 8 | d[i + 2]; n.set(k, (n.get(k) ?? 0) + 1) }
    const top = [...n].filter(([k]) => '#' + k.toString(16).padStart(6, '0') !== pal.bg.toLowerCase()).sort((a, b) => b[1] - a[1])[0]?.[0] ?? 0
    return { bg: '#' + this.r.getClearColor(new THREE.Color()).getHexString(), slab: '#' + ((this.slab.material as THREE.Material[])[1] as THREE.MeshLambertMaterial).color.getHexString(), face: '#' + top.toString(16).padStart(6, '0') }
  }
  private dropSheets() {
    for (const x of this.sheets ?? []) { this.bg.remove(x.m); x.t.dispose(); (x.m.material as THREE.Material).dispose() }   // the geometry is the top face's
    this.sheets = null; this.sheetsPainted = ''
  }
  private dropLabels() {
    if (this.labels) { this.bg.remove(this.labels); for (const o of this.labels.children) (o as THREE.Sprite).material.dispose() }
    this.atlas?.dispose(); this.labels = null; this.atlas = null
  }
  /** Part references over the boxes, all from one picture: 16 x 64 cells of 128 x 32 px. */
  private makeLabels() {
    const ps = this.boxParts.slice(0, 1024), c = document.createElement('canvas'); c.width = 2048; c.height = 2048
    const cx = c.getContext('2d')!; cx.font = '600 22px system-ui'; cx.textAlign = 'center'; cx.textBaseline = 'middle'; cx.lineWidth = 5; cx.strokeStyle = '#0b0d10'; cx.fillStyle = '#fff'
    ps.forEach((o, i) => { const x = (i % 16) * 128 + 64, y = Math.floor(i / 16) * 32 + 16; cx.strokeText(o.ref, x, y, 120); cx.fillText(o.ref, x, y, 120) })
    const atlas = new THREE.CanvasTexture(c); atlas.colorSpace = THREE.SRGBColorSpace
    const g = new THREE.Group()
    ps.forEach((o, i) => {
      const t = atlas.clone(); t.repeat.set(1 / 16, 1 / 64); t.offset.set((i % 16) / 16, 1 - (Math.floor(i / 16) + 1) / 64)
      const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, depthTest: true }))
      const b = boxOf(o.body)!, hgt = Math.max(70, Math.min(260, Math.min(b.w, b.l) * 0.5))
      sp.position.set(b.cx, b.cy, (this.T / 2 + b.h + hgt * 0.6) * (o.side ? 1 : -1)); sp.scale.set(hgt * 4, hgt, 1)   // board units: the group is already scaled to mm
      g.add(sp)
    })
    this.bg.add(g); this.labels = g; this.atlas = atlas
  }
  private drawStar() {
    for (const o of [...this.arcs.children]) { this.arcs.remove(o); dispose(o) }
    const s = this.h.state().star; if (!s || !this.model) return
    // each end on the face its part is on (a through-hole part: on the side facing up): on top of its box while the parts are
    // shown, down on the board when they are hidden, the far end then on its pad (arcEnd)
    const face = (o: PartM): 0 | 1 => o.th ? this.side : o.side, parts = this.showParts, T = this.T
    const fa = face(s.from), [ax, ay, az] = arcEnd(s.from, fa, T, parts, boxOf(s.from.body)?.h ?? 0, s.s.pin ? [s.s.pin.x, s.s.pin.y] : centre(s.from), null, null)
    const r = Math.max(12, this.size * MM * 0.0007)
    this.arcEnds = []
    for (const d of s.s.dests) {
      const fb = face(d.part), [bx, by, bz] = arcEnd(d.part, fb, T, parts, boxOf(d.part.body)?.h ?? 0, centre(d.part), d.nets, [ax, ay]), hot = d.part === s.hot, through = fa !== fb
      this.arcEnds.push([[ax, ay, az], [bx, by, bz]].map(v => v.map(Math.round)))
      const curve = new THREE.QuadraticBezierCurve3(new THREE.Vector3(ax, ay, az), new THREE.Vector3(...arcControl(ax, ay, az, bx, by, bz, fa, fb)), new THREE.Vector3(bx, by, bz))
      // to the other side: thinner and fainter, as 2D dashes it
      this.arcs.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 24, (hot ? 1.8 : 1) * r * (through ? 0.6 : 1), 5), new THREE.MeshBasicMaterial({ color: hot ? pal.hot : pal.star, transparent: !hot, opacity: through ? 0.3 : 0.6 })))
    }
  }

  // ---- the controls on the pane
  setParts(on: boolean) { this.showParts = on; this.update() }
  /** The view as it is now, for Copy picture: drawn afresh and copied at once, before the browser clears the WebGL canvas. */
  snapshot(): HTMLCanvasElement {
    if (this.dirty) { this.dirty = false; this.refresh() }
    this.r.render(this.scene, this.cam)
    const c = document.createElement('canvas'), g = this.r.domElement; c.width = g.width; c.height = g.height; c.getContext('2d')!.drawImage(g, 0, 0); return c
  }
  /** The Parts opacity slider: part bodies and models see-through below 1 (picking is unchanged). */
  setOpacity(v: number) { this.partsOp = v; this.applyOpacity(); this.draw() }
  private partsOp = 1
  private applyOpacity() {
    for (const pc of this.pieces) { const mt = pc.m.material as THREE.MeshLambertMaterial, t = this.partsOp < 1; if (mt.transparent !== t) { mt.transparent = t; mt.depthWrite = !t; mt.needsUpdate = true } mt.opacity = this.partsOp }
  }
  /** Turn the board so `side` faces up (as in 2D, the bottom is seen mirrored). */
  /** Turn the board over. The view stays on the same spot of the board, now seen from its other face. */
  setSide(side: 0 | 1, now = false) {
    this.side = side; this.scene.updateMatrixWorld(true)
    const t = this.ctl.target, spot = this.bg.worldToLocal(t.clone()); spot.z = 0   // the board point looked at, in the board
    const off = t.clone().sub(this.bg.localToWorld(spot.clone())), eye = this.cam.position.clone().sub(t)
    this.anim('flip', this.gFlip.rotation.z, side * Math.PI, v => {
      this.gFlip.rotation.z = v; this.gFlip.updateMatrixWorld(true)
      const w = this.bg.localToWorld(spot.clone()).add(off)
      this.ctl.target.copy(w); this.cam.position.copy(w).add(eye)
    }, now)
    this.update()
  }
  /** A quarter turn, clockwise seen from above. Quick presses add up: each heads for the next quarter from the last target. */
  /** Turn a quarter: dir 1 clockwise seen from above, -1 the other way. */
  rotate(dir: 1 | -1 = 1) {
    this.turn = (this.turn + dir + 4) % 4; this.turnTo -= dir * Math.PI / 2
    this.anim('turn', this.gTurn.rotation.y, this.turnTo, v => { this.gTurn.rotation.y = v })
  }
  /** Slide the view sideways (dx) or up and down (dy), as a share of the distance to the point looked at. */
  pan(dx: number, dy: number) {
    const t = this.ctl.target, d = this.cam.position.distanceTo(t)
    const right = new THREE.Vector3().setFromMatrixColumn(this.cam.matrix, 0), up = new THREE.Vector3().setFromMatrixColumn(this.cam.matrix, 1)
    const m = right.multiplyScalar(dx * d).add(up.multiplyScalar(dy * d))
    this.moveCam(this.cam.position.clone().add(m), t.clone().add(m))
  }
  /** Zoom by moving the camera towards (f < 1) or away from the point it looks at. */
  dolly(f: number) {
    const t = this.ctl.target, eye = this.cam.position.clone().sub(t), d = eye.length(), to = new THREE.Vector3().fromArray(homeward(t.toArray() as [number, number, number], d, d * f, this.home()))
    this.moveCam(to.clone().add(eye.multiplyScalar(f)), to)
  }
  /** Look straight down at the board, keeping where it is. */
  layFlat() {
    const t = this.ctl.target, d = this.cam.position.distanceTo(t)
    this.moveCam(new THREE.Vector3(t.x, t.y + d, t.z + 0.001), t.clone(), false, true)
  }
  /** The starting view: the board a little tilted, top up, nothing turned. */
  /** The distance that shows the whole board. */
  private home() { return this.size * 1.75 * Math.max(1, (this.H || 1) / (this.W || 1)) }
  /** Where the camera is, and putting it back at once (after a refresh). */
  camera() { return this.ok ? { eye: this.cam.position.toArray(), at: this.ctl.target.toArray(), turn: this.turn, turnTo: this.turnTo } : undefined }
  setCamera(c: { eye: number[]; at: number[]; turn: number; turnTo: number }) {
    if (!this.ok) return
    this.turn = c.turn; this.turnTo = c.turnTo; this.anim('turn', 0, c.turnTo, v => { this.gTurn.rotation.y = v }, true)
    this.moveCam(new THREE.Vector3().fromArray(c.eye), new THREE.Vector3().fromArray(c.at), true)
  }
  reset(now = false) {
    this.turn = 0; this.turnTo = Math.round(this.turnTo / (2 * Math.PI)) * 2 * Math.PI   // the nearest whole turn, so it never spins round
    this.anim('turn', this.gTurn.rotation.y, this.turnTo, v => { this.gTurn.rotation.y = v }, now)
    const d = this.home()   // the whole board in view, tilted towards you
    this.moveCam(new THREE.Vector3(0, d * 0.86, d * 0.5), new THREE.Vector3(0, 0, 0), now, true)
  }
  /** Look down at a board point on the top face from d mm away (for the tests: the ship is too small to click from afar). */
  /** Park the ship on this board (useBoard does it one time in three; the tests call it to be sure of one). */
  parkShip() {
    if (!this.model || this.ship) return
    this.parked = park(this.blocks, this.model.data.outline); this.ship = makeShip(); this.bg.add(this.ship); this.placeShip(this.parked, 40); this.draw()
  }
  peek(x: number, y: number, d: number) {
    const p = this.world(x, y, 0, true), dir = this.cam.position.clone().sub(this.ctl.target).normalize()
    this.moveCam(p.clone().add(dir.multiplyScalar(d)), p, true)
  }
  /** Bring a part to the middle of the view. The side up is the app's to choose (it follows the side buttons). */
  focus(o: PartM) {
    if (!this.ok || !this.model) return
    const [x, y] = centre(o), p = this.world(x, y, o.side && !o.th ? 1 : 0, true)
    const dir = this.cam.position.clone().sub(this.ctl.target).normalize(), d = Math.max(60, Math.min(this.size * 0.6, 8 * Math.hypot(o.bb[2] - o.bb[0], o.bb[3] - o.bb[1]) / MM))
    this.moveCam(p.clone().add(dir.multiplyScalar(d)), p)
  }
  /** Where a board point is in the world, on the top (0) or bottom (1) face, after the board's turn and flip (`after`: once they finish). */
  world(x: number, y: number, face: 0 | 1, after = false): THREE.Vector3 {
    const p = new THREE.Vector3(x, y, face ? this.T / 2 : -this.T / 2)
    if (!after) return this.bg.localToWorld(p)
    const fz = this.gFlip.rotation.z, ty = this.gTurn.rotation.y
    this.gFlip.rotation.z = this.side * Math.PI; this.gTurn.rotation.y = this.turnTo; this.scene.updateMatrixWorld(true)
    this.bg.localToWorld(p); this.gFlip.rotation.z = fz; this.gTurn.rotation.y = ty; this.scene.updateMatrixWorld(true)
    return p
  }
  /** Screen point of a board point on a face (for tests and placing cards). */
  project(x: number, y: number, z = 0): [number, number] {
    this.scene.updateMatrixWorld(true)
    const p = this.bg.localToWorld(new THREE.Vector3(x, y, z)).project(this.cam)
    return [(p.x + 1) / 2 * this.W, (1 - p.y) / 2 * this.H]
  }
  /** The part's top, on screen. */
  projectPart(o: PartM): [number, number] {
    const b = boxOf(o.body), [x, y] = b ? [b.cx, b.cy] : centre(o)
    return this.project(x, y, (this.T / 2 + (b?.h ?? 0)) * (o.side ? 1 : -1))
  }

  private moveCam(to: THREE.Vector3, target: THREE.Vector3, now = false, upright = false) {
    const p0 = this.cam.position.clone(), t0 = this.ctl.target.clone(), u0 = this.cam.up.clone(), U = new THREE.Vector3(0, 1, 0)
    this.anim('cam', 0, 1, a => {
      this.cam.position.lerpVectors(p0, to, a); this.ctl.target.lerpVectors(t0, target, a)
      if (upright) this.cam.up.lerpVectors(u0, U, a).normalize()   // the ship's flight tilts the camera: stand it up again
      this.cam.lookAt(this.ctl.target)
    }, now)
  }
  /** Move a value over 350 ms. A new move of the same key replaces the old one, starting from where it got to. */
  private anim(key: string, from: number, to: number, set: (v: number) => void, now = false) {
    this.tweens = this.tweens.filter(t => t.key !== key)
    if (now || matchMedia('(prefers-reduced-motion: reduce)').matches) { set(to); this.draw(); return }
    this.tweens.push({ key, from, to, t0: performance.now(), set }); this.draw()
  }
  draw() { if (this.ok && this.open && !this.raf) this.raf = requestAnimationFrame(() => this.frame()) }
  private frame() {
    this.raf = 0
    if (this.dirty) { this.dirty = false; this.refresh() }
    const now = performance.now()
    for (const t of this.tweens) { const a = Math.min(1, (now - t.t0) / 350), e = a < 0.5 ? 2 * a * a : 1 - (-2 * a + 2) ** 2 / 2; t.set(t.from + (t.to - t.from) * e) }
    const moving = this.tweens.length > 0
    this.tweens = this.tweens.filter(t => now - t.t0 < 350)
    if (this.fly) this.flyFrame(now)
    else { this.moved = false; this.ctl.update() }
    const changed = this.moved || this.dragging || !!this.fly
    this.r.render(this.scene, this.cam); this.frames++; this.h.after?.()
    if (moving || changed) { if (!this.stale && this.rest && !this.held) this.h.hover(null, this.rest); this.draw(); this.stale = true }
    else if (this.stale) { this.stale = false; this.rehover() }   // the board moved under a still pointer: name what is there now
  }
  private stale = false
  /** Where a mouse pointer rests over the canvas (null when it left, or for touch), and whether a button is down. */
  private rest: [number, number] | null = null; private held = false
  private rehover() {
    if (!this.rest || this.held) return
    const { pad, part, net } = this.pick(...this.rest, false)
    if (net != null && !pad && !part) this.h.net(net, this.rest, false); else this.h.hover(pad ?? part, this.rest)
    this.canvas.style.cursor = pad || part || net != null ? 'pointer' : 'grab'
  }

  // ---- pointer: a click on a part opens it; on a face, the pad under it acts as in 2D
  /** What is under a screen point, for notes: a pad, a part's body, and the board point there (or null off the board). */
  under(X: number, Y: number): { pad: PadM | null; part: PartM | null; spot: [number, number] | null } {
    const r = this.pick(X, Y, false); return { pad: r.pad, part: r.part, spot: r.spot ?? null }
  }
  /** A board point on screen: on face 0 (top) or 1 (bottom), lifted off it by `lift` board units (a part's top). far: the
   *  face is turned away from the camera. Null when it is behind the camera. With the layers apart, on its outer sheet. */
  anchorScreen(x: number, y: number, face: 0 | 1, lift = 0): [number, number, boolean] | null {
    if (!this.ok || !this.model || !this.W) return null
    let z = (face ? 1 : -1) * (this.T / 2 + lift)
    if (this.spread > 0 && this.sheets) { const zs = stackZ(this.sheets.length, this.spread, this.T); z = face ? zs[zs.length - 1] : zs[0] }
    this.scene.updateMatrixWorld(true)
    const w = this.bg.localToWorld(new THREE.Vector3(x, y, z)), n = this.bg.localToWorld(new THREE.Vector3(x, y, z + (face ? 1 : -1))).sub(w)
    const toCam = this.cam.position.clone().sub(w), far = n.dot(toCam) < 0
    const v = w.clone().project(this.cam); if (v.z > 1 || v.z < -1) return null
    return [(v.x + 1) / 2 * this.W, (1 - v.y) / 2 * this.H, far]
  }
  /** The board's thickness (board units), and whether part bodies are drawn (a note on a part stands on its top then). */
  get thick() { return this.T }
  get bodies() { return this.showParts && this.spread === 0 }
  private pick(X: number, Y: number, touch: boolean): { pad: PadM | null; part: PartM | null; net?: number; spot?: [number, number] } {
    if (!this.model) return { pad: null, part: null }
    const ray = new THREE.Raycaster(), n = new THREE.Vector2(X / this.W * 2 - 1, -(Y / this.H) * 2 + 1)
    ray.setFromCamera(n, this.cam)
    const faces = this.spread > 0 ? (this.sheets ?? []).map(x => x.m).filter(x => x.userData.side >= 0 && x.visible) : this.faces   // in the stack-up only the outer sheets shown have pads to click
    const hits = ray.intersectObjects([...faces, ...this.pieces.filter(pc => pc.m.visible && !pc.m.userData.leads).map(pc => pc.m)], false)
    const hit = hits[0]; if (!hit) return { pad: null, part: null }
    const pc = this.pieces.find(x => x.m === hit.object), p = this.bg.worldToLocal(hit.point.clone()), spot: [number, number] = [p.x, p.y]
    if (pc && hit.instanceId != null) return { pad: null, part: pc.parts[hit.instanceId], spot }
    const side = hit.object.userData.side as 0 | 1
    const v = new Viewport(); v.side = side
    v.k = 1 / (hit.distance * 2 * Math.tan(this.cam.fov * Math.PI / 360) / this.H * MM)   // screen pixels per board unit at that spot
    const [sx, sy] = v.toScreen(p.x, p.y)
    const cu = this.h.state().layers.copper, pad = hitPad(this.model, v, sx, sy, touch ? 12 : 4, cu)
    if (pad) return { pad, part: null, spot }
    const net = hitTrack(this.model, v, sx, sy, cu)   // a trace or via on the face that was hit, as in 2D
    return net >= 0 ? { pad: null, part: null, net, spot } : { pad: null, part: null, spot }
  }
  /** Move the board on screen by (dx, dy) pixels at the target, square to the view: no nearer, no farther. */
  private panBy(dx: number, dy: number) {
    const cam = this.cam, t = this.ctl.target, d = cam.position.distanceTo(t)
    const s = 2 * d * Math.tan((cam.fov * Math.PI) / 360) / (this.H || 1)   // mm per pixel at the target
    const right = new THREE.Vector3(1, 0, 0).applyQuaternion(cam.quaternion), up = new THREE.Vector3(0, 1, 0).applyQuaternion(cam.quaternion)
    const m = right.multiplyScalar(-dx * s).add(up.multiplyScalar(dy * s))
    cam.position.add(m); t.add(m); this.moved = true; this.h.hover(null, [0, 0]); this.draw()
  }
  private input() {
    const c = this.canvas; let down: [number, number] | null = null, moved = 0
    const at = (e: PointerEvent): [number, number] => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] }
    let pan: [number, number] | null = null   // a right or middle drag moves the board with the pointer, as a two-finger swipe does
    c.addEventListener('pointerdown', e => {
      if (e.pointerType === 'mouse' && (e.button === 1 || e.button === 2) && !this.fly && this.ctl.enabled) { pan = at(e); c.setPointerCapture(e.pointerId); c.style.cursor = 'grabbing'; return }
      down = at(e); moved = 0; this.held = true; if (this.fly) this.fly.drag = down
    })
    c.addEventListener('pointermove', e => {
      const p = at(e); this.rest = e.pointerType === 'touch' ? null : p
      if (pan) { this.panBy(p[0] - pan[0], p[1] - pan[1]); pan = p; return }
      if (this.fly) { const f = this.fly; if (f.drag) f.pull = [Math.max(-1, Math.min(1, (p[0] - f.drag[0]) / 80)), Math.max(-1, Math.min(1, (f.drag[1] - p[1]) / 80))]; return }
      if (down) { moved = Math.max(moved, Math.hypot(p[0] - down[0], p[1] - down[1])); if (moved > 5) this.h.hover(null, p); return }
      if (e.pointerType === 'touch') return
      const { pad, part, net } = this.pick(...p, false)
      if (net != null && !pad && !part) this.h.net(net, p, false); else this.h.hover(pad ?? part, p)
      c.style.cursor = pad || part || net != null ? 'pointer' : 'grab'
    })
    c.addEventListener('pointerup', e => {
      if (pan) { pan = null; c.style.cursor = 'grab'; return }
      const p = at(e), click = down && moved <= 5; down = null; this.held = false
      if (this.fly) { this.fly.drag = null; this.fly.pull = [0, 0]; return }
      if (!click) return
      if (this.onShip(...p)) { this.takeOff(); return }
      const touch = e.pointerType === 'touch'
      if (this.h.click?.(p, touch)) return
      const { pad, part, net } = this.pick(...p, touch)
      if (pad) this.h.pad(pad, p, touch); else if (part) this.h.openPart(part); else if (net != null) this.h.net(net, p, true); else this.h.hover(null, p)
    })
    c.addEventListener('pointerleave', e => { this.rest = null; this.held = false; if (e.pointerType !== 'touch') this.h.hover(null, [0, 0]) })
    c.addEventListener('contextmenu', e => e.preventDefault())
    // Touch only: two fingers pinch to zoom, by the same rule as the wheel (5 to 8 boards away, zooming out brings the
    // pivot home). OrbitControls still moves the board with two fingers; its own zoom stays off, as the wheel is ours.
    // Mouse, pen and trackpad never reach this: it reads only pointerType 'touch'.
    // A pinch starts once the gap between the fingers has changed by 10 px, so a two-finger drag does not zoom (at the
    // whole board a zoom out would pull the view back to the middle), and the gap is read once both fingers have moved.
    const fingers = new Map<number, [number, number]>(), fresh = new Set<number>(); let spread = 0, pinching = false
    const gap = () => { const [a, b] = [...fingers.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]) }
    c.addEventListener('pointerdown', e => {
      if (e.pointerType !== 'touch') return
      fingers.set(e.pointerId, at(e)); fresh.clear(); pinching = false; spread = fingers.size === 2 ? gap() : 0
      if (fingers.size > 1) { down = null; this.held = false }   // two fingers are a gesture, never a tap
    })
    c.addEventListener('pointermove', e => {
      if (e.pointerType !== 'touch' || !fingers.has(e.pointerId)) return
      fingers.set(e.pointerId, at(e)); if (fingers.size !== 2 || !spread) return
      fresh.add(e.pointerId); if (fresh.size < 2) return
      fresh.clear()
      const g = gap(); if (!g || this.fly || !this.ctl.enabled) return
      if (!pinching) { if (Math.abs(g - spread) < 10) return; pinching = true; spread = g; return }
      const t = this.ctl.target, cam = this.cam, eye = cam.position.clone().sub(t), d = eye.length()
      eye.setLength(Math.max(5, Math.min(this.size * 8, d * spread / g))); spread = g
      t.fromArray(homeward(t.toArray() as [number, number, number], d, eye.length(), this.home()))   // as the wheel: out brings the pivot home
      cam.position.copy(t).add(eye); this.moved = true; this.h.hover(null, [0, 0]); this.draw()
    })
    const lift = (e: PointerEvent) => { if (e.pointerType === 'touch' && fingers.delete(e.pointerId)) { spread = 0; pinching = false; fresh.clear() } }
    c.addEventListener('pointerup', lift); c.addEventListener('pointercancel', lift)
    c.addEventListener('wheel', e => {
      e.preventDefault(); if (this.fly || !this.ctl.enabled) return
      const w = this.wsort.gesture(e.deltaX, e.deltaY, e.deltaMode, e.ctrlKey, this.H, e.timeStamp), t = this.ctl.target, cam = this.cam
      const eye = cam.position.clone().sub(t), d = eye.length()
      if ('zoom' in w) {
        eye.setLength(Math.max(5, Math.min(this.size * 8, d * w.zoom)))
        t.fromArray(homeward(t.toArray() as [number, number, number], d, eye.length(), this.home()))   // zooming out brings the pivot back to the board
        cam.position.copy(t).add(eye)
      }
      else { this.panBy(-w.pan[0], -w.pan[1]); return }   // the board goes the way the page would scroll
      this.moved = true; this.h.hover(null, [0, 0]); this.draw()
    }, { passive: false })
  }
  // ---- the Easter egg: flying the ship
  private placeShip(s: Ship, h = s.h) {
    if (!this.ship) return
    this.ship.position.set(s.x, s.y, -(this.T / 2 + h)); this.ship.rotation.set(s.bank ?? 0, s.pitch, s.yaw, 'ZYX')   // roll about the nose: a right turn dips the right wing
  }
  private onShip(X: number, Y: number) {
    if (!this.ship?.visible) return false
    const ray = new THREE.Raycaster(); ray.setFromCamera(new THREE.Vector2(X / this.W * 2 - 1, -(Y / this.H) * 2 + 1), this.cam)
    return ray.intersectObject(this.ship, true).length > 0
  }
  private keyDown = (e: KeyboardEvent) => this.key(e, true)
  private keyUp = (e: KeyboardEvent) => this.key(e, false)
  private key(e: KeyboardEvent, down: boolean) {
    if (!this.fly || e.metaKey || e.ctrlKey || e.altKey) return
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key
    if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'a', 'd', 'w', 's', 'Shift', ' ', 'Escape'].includes(k)) return
    e.preventDefault(); e.stopImmediatePropagation()   // the app's own keys (pan, turn, search) wait until it lands
    if (k === 'Escape') { if (down) this.land(); return }
    if (down) this.fly.keys.add(k); else this.fly.keys.delete(k)
  }
  /** Take off from the parking spot: the camera follows behind, the keys steer. */
  takeOff() {
    if (!this.parked || this.fly || this.side !== 0) return
    this.fly = { s: { ...this.parked }, keys: new Set(), drag: null, pull: [0, 0], dist: 0, boom: 0, hit: null, last: performance.now(), said: 0, audio: engine() }
    this.ctl.enabled = false; this.cam.near = 0.2; this.cam.updateProjectionMatrix()
    addEventListener('keydown', this.keyDown, true); addEventListener('keyup', this.keyUp, true)
    this.canvas.focus(); this.h.say('Take-off. Arrow keys or W A S D steer, Shift is faster, Space brakes, Esc lands.'); this.draw()
  }
  /** Back to the parking spot and the ordinary view. */
  land(quiet = false) {
    const f = this.fly; if (!f) return
    this.fly = null; f.audio?.ctx.close()
    removeEventListener('keydown', this.keyDown, true); removeEventListener('keyup', this.keyUp, true)
    this.ctl.enabled = true; this.cam.near = 1; this.cam.updateProjectionMatrix(); this.cam.up.set(0, 1, 0)   // the orbit turns about the world's up
    if (this.parked) this.placeShip(this.parked, 40)
    this.h.fly?.(null)
    if (!quiet) { this.reset(); this.update() }
  }
  private flyFrame(now: number) {
    const f = this.fly!, dt = Math.min(0.05, (now - f.last) / 1000); f.last = now
    if (f.boom) {   // the crash: the ship spins away for a moment, then it is back at its spot
      this.ship!.rotation.x += dt * 12; this.ship!.scale.setScalar(Math.max(0.05, 1 - (now - f.boom) / 900))
      if (now - f.boom > 1400) { this.ship!.scale.setScalar(1); f.boom = 0; f.hit = null; f.dist = 0; f.s = { ...this.parked! }; this.placeShip(f.s) }
    } else {
      const has = (...k: string[]) => k.some(x => f.keys.has(x))
      const turn = (has('ArrowRight', 'd') ? 1 : 0) - (has('ArrowLeft', 'a') ? 1 : 0) + f.pull[0], climb = (has('ArrowUp', 'w') ? 1 : 0) - (has('ArrowDown', 's') ? 1 : 0) + f.pull[1]
      const n = step(f.s, { turn: Math.max(-1, Math.min(1, turn)), climb: Math.max(-1, Math.min(1, climb)), fast: has('Shift'), brake: has(' ') }, dt)
      f.dist += Math.hypot(n.x - f.s.x, n.y - f.s.y); f.s = n; this.placeShip(n)
      if (f.audio) f.audio.osc.frequency.setTargetAtTime(38 + n.v / 70, f.audio.ctx.currentTime, 0.1)
      const hit = crash(n, this.blocks, this.model!.data.outline)
      if (hit) {
        f.boom = now; this.crashes++
        f.hit = hit === 'board' ? 'the board' : hit === 'edge' ? 'the edge' : hit.ref
        const what = hit === 'board' ? 'Crashed into the board.' : hit === 'edge' ? 'Flew off the edge of the board.' : `Crashed into ${hit.ref}${hit.val ? ` (${hit.val})` : ''}.`
        this.h.fly?.(`${what} ${Math.round(f.dist / 100)} mm flown.`); this.h.say(what); if (f.audio) boom(f.audio.ctx)
      } else if (now - f.said > 150) {
        f.said = now
        const below = this.blocks.find(b => { const dx = n.x - b.cx, dy = n.y - b.cy, c = Math.cos(b.a), s = Math.sin(b.a); return Math.abs(dx * c + dy * s) <= b.w / 2 && Math.abs(-dx * s + dy * c) <= b.l / 2 })
        this.h.fly?.(`${below ? `Over ${below.ref}${below.val ? ` (${below.val})` : ''}` : 'Over the copper'} · ${(n.h / 100).toFixed(1)} mm up · ${Math.round(f.dist / 100)} mm flown · Esc lands`)
      }
    }
    // the camera: behind and a little above the ship, looking ahead
    const s = f.s, P = new THREE.Vector3(s.x, s.y, -(this.T / 2 + s.h)), fw = new THREE.Vector3(Math.cos(s.yaw), Math.sin(s.yaw), 0)
    this.scene.updateMatrixWorld(true)
    const eye = this.bg.localToWorld(P.clone().addScaledVector(fw, -900).add(new THREE.Vector3(0, 0, -320)))
    const look = this.bg.localToWorld(P.clone().addScaledVector(fw, 700))
    this.cam.up.copy(new THREE.Vector3(0, 0, -1).transformDirection(this.bg.matrixWorld))
    this.cam.position.copy(eye); this.cam.lookAt(look); this.ctl.target.copy(look)
  }
  /** For the tests: a hash of each face's picture and each stack-up sheet's (with whether it is shown), to compare drawings exactly. */
  pictures() {
    const h = (c: HTMLCanvasElement) => {   // read through a copy: reading a canvas itself makes Chrome draw it in software from then on
      const o = document.createElement('canvas'); o.width = c.width; o.height = c.height; const cx = o.getContext('2d', { willReadFrequently: true })!; cx.drawImage(c, 0, 0)
      const d = cx.getImageData(0, 0, o.width, o.height).data; let x = 0; for (let i = 0; i < d.length; i++) x = (Math.imul(x, 31) + d[i]) | 0; return x
    }
    return { faces: this.tex.map(t => h(t.c)), sheets: (this.sheets ?? []).map(x => [x.L, x.m.visible, x.m.position.z, h(x.c)]) }
  }
  state() {
    return { built: this.built, ok: this.ok, open: this.open, ring: this.ring, side: this.side, turn: this.turn, parts: this.boxParts.length, frames: this.frames,
      tex: this.tex.map(t => [t.c.width, t.c.height]), arcs: this.arcs.children.length, spread: this.spread,
      sheets: this.spread > 0 ? (this.sheets ?? []).filter(x => x.m.visible).map(x => x.L) : [], missing: (this.sheets ?? []).filter(x => !x.has).map(x => x.L), labels: !!this.labels?.visible, turnTo: this.turnTo, rot: this.gTurn.rotation.y, target: [this.ctl.target.x, this.ctl.target.y, this.ctl.target.z].map(v => Math.round(v)), spot: (() => { this.scene.updateMatrixWorld(true); const p = this.bg.worldToLocal(this.ctl.target.clone()); return [Math.round(p.x), Math.round(p.y)] })(), eye: this.cam.position.clone().sub(this.ctl.target).normalize().toArray().map(v => +v.toFixed(3)), dist: Math.round(this.cam.position.distanceTo(this.ctl.target)), flip: this.gFlip.rotation.z, posts: this.posts.children.length, showParts: this.showParts, arcEnds: this.arcEnds, painted: this.painted.length > 0, shaped: this.shaped, modelled: this.modelled, asModel: [...new Set(this.pieces.filter(pc => pc.m.userData.model).flatMap(pc => pc.parts.map(o => o.ref)))], asBox: [...new Set(this.pieces.filter(pc => !pc.m.userData.model).flatMap(pc => pc.parts.map(o => o.ref)))], faceKey: this.painted, fingers: this.model ? this.model.parts.filter(o => edgeFingers(o.pads)).map(o => o.ref) : [], ship: { parked: this.parked && this.ship?.visible ? [Math.round(this.parked.x), Math.round(this.parked.y)] : null, flying: !!this.fly, hit: this.fly?.hit ?? null, crashes: this.crashes, at: this.fly ? [Math.round(this.fly.s.x), Math.round(this.fly.s.y), Math.round(this.fly.s.h)] : null, bank: this.fly ? +this.fly.s.bank.toFixed(3) : 0 }, pieces: this.pieces.reduce((n, pc) => n + pc.parts.length, 0), only: this.only, partsOpacity: [...new Set(this.pieces.map(pc => (pc.m.material as THREE.Material).opacity))] }
  }
}

const pts = (r: number[]) => { const a: THREE.Vector2[] = []; for (let i = 0; i < r.length - 2; i += 2) a.push(new THREE.Vector2(r[i], r[i + 1])); return a }
function dispose(o: THREE.Object3D) {
  o.traverse(x => {
    const m = x as THREE.Mesh
    m.geometry?.dispose()
    for (const t of ([] as THREE.Material[]).concat(m.material ?? [])) t.dispose()
    if (x instanceof THREE.InstancedMesh) x.dispose()   // its matrix and colour buffers
  })
}

/** The Easter egg's ship, about 3 mm long, our own shape: a slim hull, swept wings, a fin and a glowing engine.
 *  Board units; +x is forward and -z is up (away from the top face). */
function makeShip(): THREE.Group {
  const g = new THREE.Group(), hull = new THREE.MeshLambertMaterial({ color: 0xd9dde3 }), dark = new THREE.MeshLambertMaterial({ color: 0x30343b })
  const accent = new THREE.MeshLambertMaterial({ color: 0xe0563b }), glow = new THREE.MeshBasicMaterial({ color: 0x7fd4ff })
  const put = (geo: THREE.BufferGeometry, m: THREE.Material, x: number, y: number, z: number) => { const o = new THREE.Mesh(geo, m); o.position.set(x, y, z); g.add(o); return o }
  put(new THREE.ConeGeometry(38, 140, 10).rotateZ(-Math.PI / 2), hull, 120, 0, 0)          // nose
  put(new THREE.CylinderGeometry(38, 44, 150, 10).rotateZ(Math.PI / 2), hull, -25, 0, 0)    // hull
  put(new THREE.SphereGeometry(26, 10, 8, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(-Math.PI / 2), dark, 40, 0, -28)   // canopy
  const wing = new THREE.Shape([new THREE.Vector2(40, 0), new THREE.Vector2(-90, 150), new THREE.Vector2(-120, 150), new THREE.Vector2(-90, 0)])
  for (const k of [1, -1]) {
    const w = put(new THREE.ExtrudeGeometry(wing, { depth: 10, bevelEnabled: false }), hull, 0, 0, 0); w.scale.set(1, k, 1); w.position.z = -5
    put(new THREE.BoxGeometry(40, 12, 14), accent, -100, k * 148, -5)                          // wing tips
  }
  put(new THREE.BoxGeometry(70, 8, 70).translate(0, 0, -35), accent, -75, 0, -30)            // fin
  put(new THREE.CylinderGeometry(30, 30, 12, 12).rotateZ(Math.PI / 2), glow, -106, 0, 0)    // engine
  return g
}
/** The engine's hum: a low sawtooth through a soft filter, made in the page. Null where there is no Web Audio. */
function engine() {
  try {
    const ctx = new AudioContext(), osc = ctx.createOscillator(), lp = ctx.createBiquadFilter(), gain = ctx.createGain()
    osc.type = 'sawtooth'; osc.frequency.value = 60; lp.frequency.value = 380; gain.gain.value = 0.035
    osc.connect(lp).connect(gain).connect(ctx.destination); osc.start()
    return { ctx, osc, gain }
  } catch { return null }
}
/** A crash: half a second of fading noise. */
function boom(ctx: AudioContext) {
  const n = Math.round(ctx.sampleRate * 0.6), buf = ctx.createBuffer(1, n, ctx.sampleRate), d = buf.getChannelData(0)
  for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / n) ** 3
  const src = ctx.createBufferSource(), gain = ctx.createGain(); gain.gain.value = 0.25
  src.buffer = buf; src.connect(gain).connect(ctx.destination); src.start()
}
