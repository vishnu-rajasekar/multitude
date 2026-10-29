// A small Rhino-like modelling viewport on three.js.
//
// What makes it feel like Rhino rather than a three.js demo:
//   - four views (Top, Front, Right, Perspective); double-click a title to maximise or restore;
//   - parallel views are wireframe, Perspective is shaded with edges;
//   - right-drag rotates in Perspective and pans in parallel views, Shift+right pans,
//     Ctrl+right zooms, the wheel zooms at the cursor;
//   - left-click selects, Shift adds, Ctrl removes; dragging left-to-right is a window
//     selection, right-to-left a crossing selection; selected objects turn yellow;
//   - a gumball on the selection: arrows move, boxes scale, the arc rotates;
//   - grid snap, ortho (hold Shift), and object snaps to ends and midpoints while drawing;
//   - commands typed at a command line (Box, Mass, Delete, Lock, Undo ...) with prompts.
// Units are metres, Z is up, X is east, Y is north: the same local frame as the backend.
import * as THREE from 'three'

export type Ring = [number, number][]
export interface VMass {
  id: string
  role: string
  footprint: Ring[]
  base_m: number
  floors: number
  height_m: number
  locked: boolean
  created_by: string
}
export interface SceneData {
  site: Ring[]
  context: { footprint: Ring[]; height_m: number | null }[]
  envelope: { footprint: Ring[]; base_m: number; top_m: number }[]
}
export interface Callbacks {
  onSelect: (ids: string[]) => void
  onCommit: (masses: VMass[], note: string) => void
  onPrompt: (text: string) => void
  onLog: (text: string) => void
  onCursor: (p: THREE.Vector3 | null) => void
  /** Commands the viewport does not know (spatial verbs) go here; return true if handled. */
  onUnknown?: (text: string, selected: string[]) => boolean
}

type ViewKind = 'top' | 'front' | 'right' | 'perspective'
interface View {
  kind: ViewKind
  title: string
  camera: THREE.PerspectiveCamera | THREE.OrthographicCamera
  rect: { x: number; y: number; w: number; h: number }
  target: THREE.Vector3
}

const COL = {
  bg: 0xc4c4c4, grid: 0xb2b2b2, major: 0x9c9c9c, xAxis: 0x9a4b4b, yAxis: 0x4b9a4b,
  edge: 0x111111, sel: 0xffe600, locked: 0x777777, ctx: 0x8f8f8f, ctxFill: 0xe2e2e2,
  fill: 0xf2f2f2, lockedFill: 0xb9b9b9, site: 0x000000, env: 0x1f5fbf, floor: 0xa8a8a8,
  draft: 0xff5a1f,
}
const LAYER_WIRE = 0 // edges: every view
const LAYER_SHADED = 1 // faces: Perspective only
const ORTHO_H = 70 // half height of a parallel view in metres at zoom 1
const GUMBALL_PX = 90
const SNAP_PX = 12

function shapeOf(rings: Ring[]): THREE.Shape {
  const sh = new THREE.Shape(rings[0].map(([x, y]) => new THREE.Vector2(x, y)))
  for (const h of rings.slice(1)) sh.holes.push(new THREE.Path(h.map(([x, y]) => new THREE.Vector2(x, y))))
  return sh
}

export function prism(rings: Ring[], base: number, height: number): THREE.BufferGeometry {
  const g = new THREE.ExtrudeGeometry(shapeOf(rings), { depth: Math.max(0.01, height), bevelEnabled: false })
  g.translate(0, 0, base)
  return g
}

function ringLines(rings: Ring[], z: number): THREE.BufferGeometry {
  const pts: number[] = []
  for (const r of rings) {
    for (let i = 0; i < r.length - 1; i++) pts.push(r[i][0], r[i][1], z, r[i + 1][0], r[i + 1][1], z)
  }
  return new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(pts, 3))
}

function onLayers(o: THREE.Object3D, ...layers: number[]) {
  o.layers.disableAll()
  for (const l of layers) o.layers.enable(l)
}

const clone = (ms: VMass[]): VMass[] => JSON.parse(JSON.stringify(ms))

/** Shape signature: every ring in full (rounded to 1 cm, counter-clockwise, starting at its
 * lowest-left point), base, height and storeys. Equal signatures mean the same masses whatever
 * the server did to ring start or direction (review round 5: area and centroid were not enough). */
function canonRing(r: Ring): string {
  let pts = r.slice(0, -1).map(([x, y]) => [Math.round(x * 100), Math.round(y * 100)])
  let a = 0
  for (let i = 0; i < pts.length; i++) { const [x1, y1] = pts[i], [x2, y2] = pts[(i + 1) % pts.length]; a += x1 * y2 - x2 * y1 }
  if (a < 0) pts = pts.reverse()
  let k = 0
  for (let i = 1; i < pts.length; i++) if (pts[i][0] < pts[k][0] || (pts[i][0] === pts[k][0] && pts[i][1] < pts[k][1])) k = i
  return [...pts.slice(k), ...pts.slice(0, k)].map((p) => p.join(',')).join(';')
}

function signature(ms: VMass[]): string {
  return ms.map((m) => [m.id, m.floors, m.base_m.toFixed(2), m.height_m.toFixed(2),
    canonRing(m.footprint[0]), ...m.footprint.slice(1).map(canonRing).sort()].join('|')).sort().join('#')
}

export class Engine {
  private renderer: THREE.WebGLRenderer
  private scene = new THREE.Scene()
  private views: View[] = []
  private maxed: ViewKind | null = null
  private active: View | null = null
  private massGroup = new THREE.Group()
  private ctxGroup = new THREE.Group()
  private draftGroup = new THREE.Group()
  private gumball = new THREE.Group()
  private snapMarker: THREE.Mesh
  private masses: VMass[] = []
  private selected = new Set<string>()
  private hidden = new Set<string>()
  private history: VMass[][] = []
  private future: VMass[][] = []
  private ftf = 3
  private siteCentre = new THREE.Vector3()
  private snapPoints: THREE.Vector3[] = []
  private dirty = true
  private raf = 0
  private drag: null | { mode: string; [k: string]: unknown } = null
  private cmd: null | { name: string; pts: THREE.Vector3[]; stage: string } = null
  private boxEl: HTMLDivElement
  private titles: HTMLDivElement[] = []
  private nextId = 1
  gridSnap = true
  ortho = false
  osnap = true

  private host: HTMLElement
  private cb: Callbacks

  constructor(host: HTMLElement, cb: Callbacks) {
    this.host = host
    this.cb = cb
    this.renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    this.renderer.setScissorTest(true)
    this.renderer.domElement.className = 'vp-canvas'
    host.appendChild(this.renderer.domElement)
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8a8a, 2.2))
    const sun = new THREE.DirectionalLight(0xffffff, 1.4)
    sun.position.set(-60, -100, 160)
    this.scene.add(sun)
    this.scene.add(this.ctxGroup, this.massGroup, this.draftGroup, this.gumball)
    this.snapMarker = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial({ color: COL.draft, depthTest: false }))
    this.snapMarker.renderOrder = 10
    this.snapMarker.visible = false
    this.scene.add(this.snapMarker)
    this.buildGrid()
    this.buildViews()
    this.boxEl = document.createElement('div')
    this.boxEl.className = 'vp-window'
    host.appendChild(this.boxEl)
    const el = this.renderer.domElement
    el.addEventListener('pointerdown', this.onDown)
    el.addEventListener('pointermove', this.onMove)
    el.addEventListener('pointerup', this.onUp)
    el.addEventListener('wheel', this.onWheel, { passive: false })
    el.addEventListener('contextmenu', (e) => e.preventDefault())
    el.addEventListener('dblclick', this.onDbl)
    window.addEventListener('keydown', this.onKey)
    new ResizeObserver(() => this.layout()).observe(host)
    this.layout()
    const loop = () => { if (this.dirty) this.render(); this.raf = requestAnimationFrame(loop) }
    loop()
  }

  dispose() {
    cancelAnimationFrame(this.raf)
    window.removeEventListener('keydown', this.onKey)
    this.renderer.dispose()
    this.host.innerHTML = ''
  }

  // ---------------------------------------------------------------- scene

  setFloorHeight(ftf: number) { this.ftf = ftf }

  setScene(d: SceneData) {
    this.ctxGroup.clear()
    const edgeMat = new THREE.LineBasicMaterial({ color: COL.ctx })
    const fillMat = new THREE.MeshLambertMaterial({ color: COL.ctxFill })
    for (const c of d.context) {
      const h = c.height_m ?? 3
      const g = prism(c.footprint, 0, h)
      const mesh = new THREE.Mesh(g, fillMat)
      onLayers(mesh, LAYER_SHADED)
      const edges = new THREE.LineSegments(new THREE.EdgesGeometry(g, 30), edgeMat)
      onLayers(edges, LAYER_WIRE, LAYER_SHADED)
      this.ctxGroup.add(mesh, edges)
    }
    const site = new THREE.LineSegments(ringLines(d.site, 0.02), new THREE.LineBasicMaterial({ color: COL.site }))
    onLayers(site, LAYER_WIRE, LAYER_SHADED)
    this.ctxGroup.add(site)
    const envMat = new THREE.LineDashedMaterial({ color: COL.env, dashSize: 0.8, gapSize: 0.6 })
    for (const t of d.envelope) {
      const e = new THREE.LineSegments(new THREE.EdgesGeometry(prism(t.footprint, t.base_m, t.top_m - t.base_m), 30), envMat)
      e.computeLineDistances()
      onLayers(e, LAYER_WIRE, LAYER_SHADED)
      this.ctxGroup.add(e)
    }
    // Site corners and mids are snap points; masses add theirs on update.
    this.siteCentre = this.centre(d.site[0])
    this.siteSnaps = d.site.flatMap((r) => this.ringSnaps(r))
    this.zoomExtents()
  }

  private siteSnaps: THREE.Vector3[] = []

  private ringSnaps(r: Ring): THREE.Vector3[] {
    const out: THREE.Vector3[] = []
    for (let i = 0; i < r.length - 1; i++) {
      out.push(new THREE.Vector3(r[i][0], r[i][1], 0))
      out.push(new THREE.Vector3((r[i][0] + r[i + 1][0]) / 2, (r[i][1] + r[i + 1][1]) / 2, 0))
    }
    return out
  }

  private centre(r: Ring): THREE.Vector3 {
    let x = 0, y = 0
    const n = r.length - 1
    for (let i = 0; i < n; i++) { x += r[i][0]; y += r[i][1] }
    return new THREE.Vector3(x / n, y / n, 0)
  }

  /** Replace the masses (from the server, or after undo). Keeps the selection where possible.
   *
   * A server reply that only confirms the last local edit (same masses, perhaps re-ordered
   * points) changes nothing in the undo history. A reply that differs is a change made
   * elsewhere (a spatial verb, a recipe), so the state before it goes on the undo stack and
   * Undo steps back over it (review round 4). */
  setMasses(ms: VMass[], resetHistory = false) {
    if (resetHistory) { this.history = []; this.future = [] }
    else if (signature(ms) !== signature(this.masses)) { this.history.push(clone(this.masses)); this.future = [] }
    this.masses = clone(ms)
    for (const m of ms) { const n = Number(m.id.replace(/\D/g, '')); if (m.id.startsWith('h') && n >= this.nextId) this.nextId = n + 1 }
    for (const id of [...this.selected]) if (!ms.some((m) => m.id === id)) this.selected.delete(id)
    this.rebuildMasses()
  }

  select(ids: string[]) {
    this.selected = new Set(ids.filter((id) => this.masses.some((m) => m.id === id && !m.locked)))
    this.rebuildMasses()
    this.cb.onSelect([...this.selected])
  }

  getMasses() { return clone(this.masses) }

  getSelected() { return [...this.selected] }

  private rebuildMasses() {
    this.massGroup.clear()
    this.snapPoints = [...this.siteSnaps]
    for (const m of this.masses) {
      if (this.hidden.has(m.id)) continue
      const sel = this.selected.has(m.id)
      const g = prism(m.footprint, m.base_m, m.height_m)
      const mesh = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ color: m.locked ? COL.lockedFill : COL.fill }))
      mesh.userData.id = m.id
      onLayers(mesh, LAYER_SHADED)
      const edges = new THREE.LineSegments(new THREE.EdgesGeometry(g, 30),
        new THREE.LineBasicMaterial({ color: sel ? COL.sel : m.locked ? COL.locked : COL.edge }))
      edges.userData.id = m.id
      onLayers(edges, LAYER_WIRE, LAYER_SHADED)
      if (sel) edges.renderOrder = 2
      // Storey lines: thin rings at every floor, so storeys read like a massing model.
      const levels = new THREE.Group()
      for (let k = 1; k < m.floors; k++) {
        const z = m.base_m + (m.height_m / m.floors) * k
        const l = new THREE.LineSegments(ringLines(m.footprint, z), new THREE.LineBasicMaterial({ color: sel ? COL.sel : COL.floor }))
        onLayers(l, LAYER_SHADED)
        levels.add(l)
      }
      this.massGroup.add(mesh, edges, levels)
      for (const r of m.footprint) this.snapPoints.push(...this.ringSnaps(r).map((p) => p.setZ(m.base_m)))
    }
    this.buildGumball()
    this.dirty = true
  }

  private buildGrid() {
    const pts: number[] = [], major: number[] = []
    const N = 150
    for (let i = -N; i <= N; i += 1) {
      const arr = i % 10 === 0 ? major : pts
      if (i === 0) continue
      arr.push(-N, i, 0, N, i, 0, i, -N, 0, i, N, 0)
    }
    const mk = (a: number[], c: number) => {
      const l = new THREE.LineSegments(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(a, 3)), new THREE.LineBasicMaterial({ color: c }))
      onLayers(l, LAYER_WIRE, LAYER_SHADED)
      return l
    }
    this.gridGroup.add(mk(pts, COL.grid), mk(major, COL.major), mk([-N, 0, 0, N, 0, 0], COL.xAxis), mk([0, -N, 0, 0, N, 0], COL.yAxis))
    this.scene.add(this.gridGroup)
  }

  private gridGroup = new THREE.Group()

  // ---------------------------------------------------------------- views

  private buildViews() {
    const mk = (kind: ViewKind, title: string): View => {
      const camera = kind === 'perspective' ? new THREE.PerspectiveCamera(40, 1, 0.5, 4000) : new THREE.OrthographicCamera(-1, 1, 1, -1, -2000, 4000)
      camera.up.set(0, 0, 1)
      if (kind === 'top') camera.up.set(0, 1, 0)
      camera.layers.disableAll()
      camera.layers.enable(LAYER_WIRE)
      if (kind === 'perspective') camera.layers.enable(LAYER_SHADED)
      return { kind, title, camera, rect: { x: 0, y: 0, w: 1, h: 1 }, target: new THREE.Vector3() }
    }
    this.views = [mk('top', 'Top'), mk('perspective', 'Perspective'), mk('front', 'Front'), mk('right', 'Right')]
    for (const v of this.views) {
      const t = document.createElement('div')
      t.className = 'vp-title'
      t.textContent = v.title
      t.title = 'Double-click to maximise or restore'
      t.addEventListener('dblclick', () => this.toggleMax(v.kind))
      this.host.appendChild(t)
      this.titles.push(t)
    }
    this.active = this.views[1]
  }

  private placeCamera(v: View) {
    const t = v.target
    const c = v.camera
    if (v.kind === 'top') c.position.set(t.x, t.y, t.z + 1000)
    else if (v.kind === 'front') c.position.set(t.x, t.y - 1000, t.z)
    else if (v.kind === 'right') c.position.set(t.x + 1000, t.y, t.z)
    c.lookAt(t)
  }

  zoomExtents() {
    const c = this.siteCentre
    for (const v of this.views) {
      v.target.copy(c).setZ(v.kind === 'top' ? 0 : 8)
      if (v.kind === 'perspective') {
        v.camera.position.set(c.x - 70, c.y - 95, 80)
        v.camera.lookAt(v.target)
      } else {
        (v.camera as THREE.OrthographicCamera).zoom = 1.4
        this.placeCamera(v)
      }
    }
    this.layout()
  }

  toggleMax(kind: ViewKind) {
    this.maxed = this.maxed === kind ? null : kind
    this.layout()
  }

  private layout() {
    const W = this.host.clientWidth, H = this.host.clientHeight
    if (!W || !H) return
    this.renderer.setSize(W, H)
    const gap = 2
    const hw = (W - gap) / 2, hh = (H - gap) / 2
    const pos: Record<ViewKind, [number, number]> = { top: [0, 0], perspective: [1, 0], front: [0, 1], right: [1, 1] }
    this.views.forEach((v, i) => {
      const show = !this.maxed || this.maxed === v.kind
      if (this.maxed === v.kind) v.rect = { x: 0, y: 0, w: W, h: H }
      else if (!this.maxed) v.rect = { x: pos[v.kind][0] * (hw + gap), y: pos[v.kind][1] * (hh + gap), w: hw, h: hh }
      else v.rect = { x: 0, y: 0, w: 0, h: 0 }
      const aspect = v.rect.w / Math.max(1, v.rect.h)
      if (v.camera instanceof THREE.PerspectiveCamera) v.camera.aspect = aspect
      else Object.assign(v.camera, { left: -ORTHO_H * aspect, right: ORTHO_H * aspect, top: ORTHO_H, bottom: -ORTHO_H })
      v.camera.updateProjectionMatrix()
      const t = this.titles[i]
      t.style.display = show ? 'block' : 'none'
      t.style.left = `${v.rect.x + 6}px`
      t.style.top = `${v.rect.y + 4}px`
      t.classList.toggle('on', this.active === v)
    })
    this.dirty = true
  }

  private viewAt(x: number, y: number): View | null {
    return this.views.find((v) => v.rect.w > 0 && x >= v.rect.x && x < v.rect.x + v.rect.w && y >= v.rect.y && y < v.rect.y + v.rect.h) ?? null
  }

  /** World units per screen pixel at a point, for constant-size widgets and snapping. */
  private pxSize(v: View, at: THREE.Vector3): number {
    if (v.camera instanceof THREE.OrthographicCamera) return (2 * ORTHO_H) / v.camera.zoom / v.rect.h
    const d = v.camera.position.distanceTo(at)
    return (2 * d * Math.tan((v.camera.fov * Math.PI) / 360)) / v.rect.h
  }

  private render() {
    this.dirty = false
    const H = this.host.clientHeight
    this.renderer.setScissorTest(false)
    this.renderer.setClearColor(0x6b6b6b)
    this.renderer.clear()
    this.renderer.setScissorTest(true)
    for (const v of this.views) {
      if (v.rect.w <= 0) continue
      const { x, y, w, h } = v.rect
      this.renderer.setViewport(x, H - y - h, w, h)
      this.renderer.setScissor(x, H - y - h, w, h)
      this.renderer.setClearColor(COL.bg)
      this.renderer.clear()
      this.gumball.scale.setScalar(this.pxSize(v, this.gumball.position) * GUMBALL_PX)
      this.snapMarker.scale.setScalar(this.pxSize(v, this.snapMarker.position) * 7)
      this.renderer.render(this.scene, v.camera)
    }
  }

  // ---------------------------------------------------------------- gumball

  private buildGumball() {
    this.gumball.clear()
    const sel = this.masses.filter((m) => this.selected.has(m.id))
    this.gumball.visible = sel.length > 0 && !this.cmd
    if (!sel.length) return
    const box = new THREE.Box3()
    for (const m of sel) for (const [x, y] of m.footprint[0]) box.expandByPoint(new THREE.Vector3(x, y, m.base_m))
    const c = box.getCenter(new THREE.Vector3())
    this.gumball.position.set(c.x, c.y, box.min.z)
    const axes: [string, THREE.Vector3, number][] = [['x', new THREE.Vector3(1, 0, 0), 0xd23c3c], ['y', new THREE.Vector3(0, 1, 0), 0x2fa84a], ['z', new THREE.Vector3(0, 0, 1), 0x2f63d2]]
    const mat = (c: number) => new THREE.MeshBasicMaterial({ color: c, depthTest: false, transparent: true })
    for (const [name, dir, color] of axes) {
      const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir)
      const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 0.85, 6), mat(color))
      shaft.position.copy(dir.clone().multiplyScalar(0.425)); shaft.quaternion.copy(q)
      const cone = new THREE.Mesh(new THREE.ConeGeometry(0.05, 0.16, 12), mat(color))
      cone.position.copy(dir.clone().multiplyScalar(0.92)); cone.quaternion.copy(q)
      const hit = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 1.0, 6), new THREE.MeshBasicMaterial({ visible: false }))
      hit.position.copy(dir.clone().multiplyScalar(0.55)); hit.quaternion.copy(q)
      hit.userData.handle = `move-${name}`
      const scale = new THREE.Mesh(new THREE.BoxGeometry(0.07, 0.07, 0.07), mat(color))
      scale.position.copy(dir.clone().multiplyScalar(0.6)); scale.userData.handle = `scale-${name}`
      this.gumball.add(shaft, cone, hit, scale)
    }
    const arc = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.012, 6, 24, Math.PI / 2), mat(0x2f63d2))
    arc.rotation.z = Math.PI / 8
    const arcHit = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.06, 6, 24, Math.PI / 2), new THREE.MeshBasicMaterial({ visible: false }))
    arcHit.rotation.z = Math.PI / 8
    arcHit.userData.handle = 'rotate-z'
    this.gumball.add(arc, arcHit)
    this.gumball.traverse((o) => { o.renderOrder = 20; onLayers(o, LAYER_WIRE, LAYER_SHADED) })
  }

  // ---------------------------------------------------------------- picking

  private ray(v: View, x: number, y: number): THREE.Raycaster {
    const r = new THREE.Raycaster()
    r.layers.enableAll()
    const ndc = new THREE.Vector2(((x - v.rect.x) / v.rect.w) * 2 - 1, -((y - v.rect.y) / v.rect.h) * 2 + 1)
    r.setFromCamera(ndc, v.camera)
    return r
  }

  private pickHandle(v: View, x: number, y: number): string | null {
    if (!this.gumball.visible) return null
    this.gumball.scale.setScalar(this.pxSize(v, this.gumball.position) * GUMBALL_PX)
    this.gumball.updateMatrixWorld(true)
    const hits = this.ray(v, x, y).intersectObjects(this.gumball.children, false)
    const h = hits.find((i) => i.object.userData.handle)
    return h ? String(h.object.userData.handle) : null
  }

  private pickMass(v: View, x: number, y: number): string | null {
    const meshes = this.massGroup.children.filter((o) => o instanceof THREE.Mesh)
    const hit = this.ray(v, x, y).intersectObjects(meshes, false)[0]
    const id = hit?.object.userData.id as string | undefined
    const m = this.masses.find((mm) => mm.id === id)
    return m && !m.locked ? m.id : null
  }

  /** A point on the construction plane (z = 0), with grid snap, object snap and ortho. */
  private planePoint(v: View, x: number, y: number, from?: THREE.Vector3): { p: THREE.Vector3; snap: string } | null {
    const r = this.ray(v, x, y)
    let plane = new THREE.Plane(new THREE.Vector3(0, 0, 1), 0)
    if (v.kind === 'front') plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -(from?.y ?? this.siteCentre.y))
    if (v.kind === 'right') plane = new THREE.Plane(new THREE.Vector3(1, 0, 0), -(from?.x ?? this.siteCentre.x))
    const p = r.ray.intersectPlane(plane, new THREE.Vector3())
    if (!p) return null
    if (this.osnap) {
      const tol = this.pxSize(v, p) * SNAP_PX
      let best: THREE.Vector3 | null = null, bd = tol
      for (const s of this.snapPoints) { const d = s.distanceTo(p); if (d < bd) { bd = d; best = s } }
      if (best) return { p: best.clone(), snap: 'snap' }
    }
    if (from && this.ortho) {
      const d = p.clone().sub(from)
      if (Math.abs(d.x) > Math.abs(d.y)) p.y = from.y
      else p.x = from.x
    }
    if (this.gridSnap) { p.x = Math.round(p.x); p.y = Math.round(p.y); p.z = Math.round(p.z) }
    return { p, snap: this.gridSnap ? 'grid' : '' }
  }

  /** Height picked by moving the mouse: intersect a vertical plane through `at` facing the camera. */
  private heightAt(v: View, x: number, y: number, at: THREE.Vector3): number | null {
    if (v.kind === 'top') return null
    const r = this.ray(v, x, y)
    const n = v.camera.getWorldDirection(new THREE.Vector3()).setZ(0)
    if (n.lengthSq() < 1e-6) return null
    const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(n.normalize(), at)
    const p = r.ray.intersectPlane(plane, new THREE.Vector3())
    if (!p) return null
    return Math.max(this.ftf, Math.round((p.z - at.z) / this.ftf) * this.ftf)
  }

  // ---------------------------------------------------------------- pointer

  private local(e: PointerEvent | WheelEvent | MouseEvent) {
    const r = this.renderer.domElement.getBoundingClientRect()
    return { x: e.clientX - r.left, y: e.clientY - r.top }
  }

  private onDown = (e: PointerEvent) => {
    const { x, y } = this.local(e)
    const v = this.viewAt(x, y)
    if (!v) return
    if (this.active !== v) { this.active = v; this.layout() }
    this.renderer.domElement.setPointerCapture(e.pointerId)
    if (e.button === 2 || e.button === 1) {
      if (this.cmd && e.button === 2 && this.cmd.name === 'mass' && this.cmd.stage === 'points') { this.finishMassOutline(); return }
      const mode = e.button === 1 || e.shiftKey || v.kind !== 'perspective' ? 'pan' : e.ctrlKey ? 'zoom' : 'orbit'
      this.drag = { mode, v, x, y }
      return
    }
    if (this.cmd) { this.commandClick(v, x, y); return }
    const handle = this.pickHandle(v, x, y)
    if (handle) {
      this.drag = { mode: handle, v, x, y, start: clone(this.masses), origin: this.gumball.position.clone() }
      return
    }
    this.drag = { mode: 'select', v, x, y, shift: e.shiftKey, ctrl: e.ctrlKey || e.metaKey }
  }

  private onMove = (e: PointerEvent) => {
    const { x, y } = this.local(e)
    const v = this.viewAt(x, y)
    if (v) {
      const hp = this.planePoint(v, x, y, this.cmd?.pts.at(-1))
      this.cb.onCursor(hp?.p ?? null)
      if (this.cmd) this.commandHover(v, x, y)
    }
    const d = this.drag
    if (!d) return
    const dv = d.v as View
    const dx = x - (d.x as number), dy = y - (d.y as number)
    if (d.mode === 'orbit') this.orbit(dv, dx, dy)
    else if (d.mode === 'pan') this.pan(dv, dx, dy)
    else if (d.mode === 'zoom') this.zoom(dv, Math.exp(dy * 0.01), null)
    else if (d.mode === 'select') { this.showWindow(d.x as number, d.y as number, x, y); return }
    else if (String(d.mode).match(/^(move|scale|rotate)/)) { this.gumballDrag(dv, x, y); return }
    d.x = x; d.y = y
  }

  private onUp = (e: PointerEvent) => {
    const { x, y } = this.local(e)
    const d = this.drag
    this.drag = null
    if (!d) return
    if (d.mode === 'select') {
      this.boxEl.style.display = 'none'
      const v = d.v as View
      if (Math.abs(x - (d.x as number)) < 4 && Math.abs(y - (d.y as number)) < 4) {
        const id = this.pickMass(v, x, y)
        const s = new Set(d.shift || d.ctrl ? this.selected : [])
        if (id) { if (d.ctrl) s.delete(id); else s.add(id) }
        this.select([...s])
      } else this.windowSelect(v, d.x as number, d.y as number, x, y, !!d.shift, !!d.ctrl)
    } else if (String(d.mode).match(/^(move|scale|rotate)/) && d.moved) {
      this.commit(String(d.note ?? d.mode), d.start as VMass[])
    }
  }

  private onWheel = (e: WheelEvent) => {
    e.preventDefault()
    const { x, y } = this.local(e)
    const v = this.viewAt(x, y)
    if (v) this.zoom(v, Math.exp(e.deltaY * 0.0015), { x, y })
  }

  private onDbl = (e: MouseEvent) => {
    const { x, y } = this.local(e)
    const v = this.viewAt(x, y)
    if (v && y - v.rect.y < 22 && x - v.rect.x < 120) this.toggleMax(v.kind)
  }

  private orbit(v: View, dx: number, dy: number) {
    const off = v.camera.position.clone().sub(v.target)
    const s = new THREE.Spherical().setFromVector3(new THREE.Vector3(off.x, off.z, -off.y))
    s.theta -= dx * 0.008
    s.phi = Math.min(Math.PI - 0.05, Math.max(0.05, s.phi - dy * 0.008))
    const o = new THREE.Vector3().setFromSpherical(s)
    v.camera.position.copy(v.target).add(new THREE.Vector3(o.x, -o.z, o.y))
    v.camera.lookAt(v.target)
    this.dirty = true
  }

  private pan(v: View, dx: number, dy: number) {
    const s = this.pxSize(v, v.target)
    const right = new THREE.Vector3().setFromMatrixColumn(v.camera.matrixWorld, 0)
    const up = new THREE.Vector3().setFromMatrixColumn(v.camera.matrixWorld, 1)
    const move = right.multiplyScalar(-dx * s).add(up.multiplyScalar(dy * s))
    v.camera.position.add(move); v.target.add(move)
    this.dirty = true
  }

  private zoom(v: View, f: number, at: { x: number; y: number } | null) {
    if (v.camera instanceof THREE.OrthographicCamera) {
      const before = at ? this.ray(v, at.x, at.y).ray.origin.clone() : null
      v.camera.zoom = Math.min(80, Math.max(0.05, v.camera.zoom / f))
      v.camera.updateProjectionMatrix()
      if (before && at) {
        const after = this.ray(v, at.x, at.y).ray.origin
        const shift = before.sub(after)
        v.camera.position.add(shift); v.target.add(shift)
      }
    } else {
      let focus = v.target.clone()
      if (at) {
        const hit = this.ray(v, at.x, at.y).ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 0, 1), 0), new THREE.Vector3())
        if (hit && hit.distanceTo(v.camera.position) < 2000) focus = hit
      }
      v.camera.position.sub(focus).multiplyScalar(f).add(focus)
      v.target.sub(focus).multiplyScalar(f).add(focus)
      v.camera.lookAt(v.target)
    }
    this.dirty = true
  }

  // ---------------------------------------------------------------- selection

  private showWindow(x0: number, y0: number, x1: number, y1: number) {
    const b = this.boxEl
    b.style.display = 'block'
    b.style.left = `${Math.min(x0, x1)}px`; b.style.top = `${Math.min(y0, y1)}px`
    b.style.width = `${Math.abs(x1 - x0)}px`; b.style.height = `${Math.abs(y1 - y0)}px`
    b.classList.toggle('crossing', x1 < x0)
  }

  private windowSelect(v: View, x0: number, y0: number, x1: number, y1: number, add: boolean, remove: boolean) {
    const crossing = x1 < x0
    const [ax, bx] = [Math.min(x0, x1), Math.max(x0, x1)], [ay, by] = [Math.min(y0, y1), Math.max(y0, y1)]
    const s = new Set(add || remove ? this.selected : [])
    for (const m of this.masses) {
      if (m.locked || this.hidden.has(m.id)) continue
      const pts = m.footprint[0].flatMap(([px, py]) => [new THREE.Vector3(px, py, m.base_m), new THREE.Vector3(px, py, m.base_m + m.height_m)])
      const scr = pts.map((p) => {
        const q = p.clone().project(v.camera)
        return [v.rect.x + ((q.x + 1) / 2) * v.rect.w, v.rect.y + ((1 - q.y) / 2) * v.rect.h]
      })
      const inside = scr.map(([sx, sy]) => sx >= ax && sx <= bx && sy >= ay && sy <= by)
      const minx = Math.min(...scr.map((p) => p[0])), maxx = Math.max(...scr.map((p) => p[0]))
      const miny = Math.min(...scr.map((p) => p[1])), maxy = Math.max(...scr.map((p) => p[1]))
      const touches = !(maxx < ax || minx > bx || maxy < ay || miny > by)
      const hit = crossing ? touches : inside.every(Boolean)
      if (hit) { if (remove) s.delete(m.id); else s.add(m.id) }
    }
    this.select([...s])
  }

  // ---------------------------------------------------------------- gumball drag

  private gumballDrag(v: View, x: number, y: number) {
    const d = this.drag!
    const origin = d.origin as THREE.Vector3
    const start = d.start as VMass[]
    const mode = String(d.mode)
    const axisName = mode.split('-')[1]
    const axis = new THREE.Vector3(axisName === 'x' ? 1 : 0, axisName === 'y' ? 1 : 0, axisName === 'z' ? 1 : 0)
    const r0 = this.ray(v, d.x as number, d.y as number), r1 = this.ray(v, x, y)
    let next = clone(start)
    if (mode.startsWith('rotate')) {
      const plane = new THREE.Plane(new THREE.Vector3(0, 0, 1), -origin.z)
      const a = r0.ray.intersectPlane(plane, new THREE.Vector3()), b = r1.ray.intersectPlane(plane, new THREE.Vector3())
      if (!a || !b) return
      let ang = Math.atan2(b.y - origin.y, b.x - origin.x) - Math.atan2(a.y - origin.y, a.x - origin.x)
      ang = Math.round((ang * 180) / Math.PI / 5) * 5
      const c = Math.cos((ang * Math.PI) / 180), s = Math.sin((ang * Math.PI) / 180)
      next = next.map((m) => (this.selected.has(m.id) ? { ...m, footprint: m.footprint.map((ring) => ring.map(([px, py]) => {
        const dx = px - origin.x, dy = py - origin.y
        return [origin.x + dx * c - dy * s, origin.y + dx * s + dy * c] as [number, number]
      })) } : m))
      d.note = `Rotate ${ang} deg`
    } else {
      // Drag plane: contains the axis and faces the camera as much as possible.
      const camDir = v.camera.getWorldDirection(new THREE.Vector3())
      const n = axis.clone().cross(camDir).cross(axis).normalize()
      if (n.lengthSq() < 1e-6) return
      const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(n, origin)
      const a = r0.ray.intersectPlane(plane, new THREE.Vector3()), b = r1.ray.intersectPlane(plane, new THREE.Vector3())
      if (!a || !b) return
      let t = b.sub(a).dot(axis)
      if (mode.startsWith('move')) {
        if (axisName === 'z') t = Math.round(t / this.ftf) * this.ftf
        else if (this.gridSnap) t = Math.round(t)
        next = next.map((m) => {
          if (!this.selected.has(m.id)) return m
          if (axisName === 'z') return { ...m, base_m: Math.max(0, m.base_m + t) }
          return { ...m, footprint: m.footprint.map((ring) => ring.map(([px, py]) => [px + axis.x * t, py + axis.y * t] as [number, number])) }
        })
        d.note = axisName === 'z' ? `Lift ${t / this.ftf} storeys` : `Move ${axisName.toUpperCase()} ${t.toFixed(1)} m`
      } else if (axisName === 'z') {
        const dk = Math.round(t / this.ftf)
        next = next.map((m) => (this.selected.has(m.id) ? { ...m, floors: Math.max(1, m.floors + dk), height_m: Math.max(1, m.floors + dk) * this.ftf } : m))
        d.note = `Storeys ${dk >= 0 ? '+' : ''}${dk}`
      } else {
        const reach = 30
        const f = Math.max(0.1, (reach + (this.gridSnap ? Math.round(t) : t)) / reach)
        next = next.map((m) => (this.selected.has(m.id) ? { ...m, footprint: m.footprint.map((ring) => ring.map(([px, py]) => (axisName === 'x'
          ? [origin.x + (px - origin.x) * f, py] : [px, origin.y + (py - origin.y) * f]) as [number, number])) } : m))
        d.note = `Scale ${axisName.toUpperCase()} x${f.toFixed(2)}`
      }
    }
    d.moved = true
    this.masses = next
    this.rebuildMasses()
    this.gumball.position.copy(origin)
    this.cb.onPrompt(String(d.note))
  }

  // ---------------------------------------------------------------- commands

  private commit(note: string, before?: VMass[]) {
    this.history.push(before ?? clone(this.masses))
    this.future = []
    this.cb.onLog(note)
    this.cb.onCommit(clone(this.masses), note)
  }

  private change(note: string, fn: (ms: VMass[]) => VMass[]) {
    const before = clone(this.masses)
    this.masses = fn(clone(this.masses))
    this.rebuildMasses()
    this.commit(note, before)
  }

  undo() {
    const prev = this.history.pop()
    if (!prev) { this.cb.onLog('Nothing to undo'); return }
    this.future.push(clone(this.masses))
    this.masses = prev
    this.rebuildMasses()
    this.cb.onLog('Undo')
    this.cb.onCommit(clone(this.masses), 'Undo')
  }

  redo() {
    const next = this.future.pop()
    if (!next) { this.cb.onLog('Nothing to redo'); return }
    this.history.push(clone(this.masses))
    this.masses = next
    this.rebuildMasses()
    this.cb.onLog('Redo')
    this.cb.onCommit(clone(this.masses), 'Redo')
  }

  private onKey = (e: KeyboardEvent) => {
    const t = e.target as HTMLElement
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA') && !t.classList.contains('vp-cmd')) return
    const mod = e.ctrlKey || e.metaKey
    if (mod && e.key.toLowerCase() === 'z') { e.preventDefault(); if (e.shiftKey) this.redo(); else this.undo() }
    else if (mod && e.key.toLowerCase() === 'y') { e.preventDefault(); this.redo() }
    else if (mod && e.key.toLowerCase() === 'a' && t?.classList.contains('vp-cmd') === false) { e.preventDefault(); this.run('SelAll') }
    else if (e.key === 'Escape') { if (this.cmd) this.cancel(); else this.select([]) }
    else if ((e.key === 'Delete' || e.key === 'Backspace') && !t?.classList.contains('vp-cmd') && this.selected.size) this.run('Delete')
    else if (e.key === 'Enter' && this.cmd?.name === 'mass' && this.cmd.stage === 'points' && !t?.classList.contains('vp-cmd')) this.finishMassOutline()
  }

  cancel() {
    this.cmd = null
    this.draftGroup.clear()
    this.snapMarker.visible = false
    this.buildGumball()
    this.cb.onPrompt('Command:')
    this.dirty = true
  }

  /** Run a typed command, or feed a value to the command in progress. Returns false if unknown. */
  run(input: string): boolean {
    const text = input.trim()
    if (!text) { if (this.cmd?.name === 'mass' && this.cmd.stage === 'points') this.finishMassOutline(); return true }
    if (this.cmd) return this.commandValue(text)
    const [word, ...args] = text.split(/\s+/)
    const name = word.toLowerCase()
    const sel = () => this.masses.filter((m) => this.selected.has(m.id))
    this.cb.onLog(`Command: ${text}`)
    switch (name) {
      case 'box':
        this.cmd = { name: 'box', pts: [], stage: 'corner1' }
        this.gumball.visible = false
        this.cb.onPrompt('First corner of base (click, or type x,y):')
        return true
      case 'mass': case 'polyline': case 'extrudecrv':
        this.cmd = { name: 'mass', pts: [], stage: 'points' }
        this.gumball.visible = false
        this.cb.onPrompt('Start of outline (click points; Enter or right-click to close):')
        return true
      case 'delete':
        if (!sel().length) { this.cb.onLog('Select objects to delete'); return true }
        this.change(`Delete ${sel().length}`, (ms) => ms.filter((m) => !this.selected.has(m.id)))
        this.select([])
        return true
      case 'copy': {
        const off = Number(args[0] ?? 0) || 0
        const copies = sel().map((m) => ({ ...clone([m])[0], id: `h${this.nextId++}`, locked: false, footprint: m.footprint.map((r) => r.map(([px, py]) => [px + off, py] as [number, number])) }))
        this.change(`Copy ${copies.length}`, (ms) => [...ms, ...copies])
        this.select(copies.map((c) => c.id))
        return true
      }
      case 'lock':
        this.change(`Lock ${sel().length}`, (ms) => ms.map((m) => (this.selected.has(m.id) ? { ...m, locked: true } : m)))
        this.select([])
        return true
      case 'unlock': case 'unlockall':
        this.change('Unlock all', (ms) => ms.map((m) => ({ ...m, locked: false })))
        return true
      case 'hide':
        for (const m of sel()) this.hidden.add(m.id)
        this.select([])
        return true
      case 'show':
        this.hidden.clear(); this.rebuildMasses()
        return true
      case 'selall':
        this.select(this.masses.filter((m) => !m.locked && !this.hidden.has(m.id)).map((m) => m.id))
        return true
      case 'selnone':
        this.select([])
        return true
      case 'floors': case 'storeys': {
        const n = Math.round(Number(args[0]))
        if (!(n >= 1)) { this.cb.onLog('Usage: Floors 6'); return true }
        this.change(`Storeys ${n}`, (ms) => ms.map((m) => (this.selected.has(m.id) ? { ...m, floors: n, height_m: n * this.ftf } : m)))
        return true
      }
      case 'lift': {
        const n = Math.round(Number(args[0] ?? 1))
        this.change(`Lift ${n} storeys`, (ms) => ms.map((m) => (this.selected.has(m.id) ? { ...m, base_m: Math.max(0, m.base_m + n * this.ftf) } : m)))
        return true
      }
      case 'undo': this.undo(); return true
      case 'redo': this.redo(); return true
      case 'ze': case 'zoom': case 'zoomextents': this.zoomExtents(); return true
      case '4view': this.maxed = null; this.layout(); return true
      case 'maxview': this.toggleMax(this.active?.kind ?? 'perspective'); return true
      case 'grid': case 'snap': this.gridSnap = !this.gridSnap; this.cb.onLog(`Grid snap ${this.gridSnap ? 'on' : 'off'}`); return true
      case 'ortho': this.ortho = !this.ortho; this.cb.onLog(`Ortho ${this.ortho ? 'on' : 'off'}`); return true
      case 'osnap': this.osnap = !this.osnap; this.cb.onLog(`Object snap ${this.osnap ? 'on' : 'off'}`); return true
      default:
        if (this.cb.onUnknown?.(text, [...this.selected])) return true
        this.cb.onLog(`Unknown command: ${word}`)
        return false
    }
  }

  private commandValue(text: string): boolean {
    const c = this.cmd!
    const last = c.pts.at(-1)
    const xy = text.match(/^(@)?\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)$/)
    if (c.stage === 'height') {
      const h = Number(text)
      if (!(h > 0)) { this.cb.onLog('Type a height in metres'); return true }
      this.finishHeight(Math.max(1, Math.round(h / this.ftf)))
      return true
    }
    if (xy) {
      const p = new THREE.Vector3(Number(xy[2]), Number(xy[3]), 0)
      if (xy[1] && last) p.add(last)
      this.addPoint(p)
      return true
    }
    if (c.name === 'box' && c.stage === 'corner2' && last && /^-?[\d.]+$/.test(text)) {
      const L = Number(text)
      this.addPoint(last.clone().add(new THREE.Vector3(L, L, 0)))
      return true
    }
    this.cb.onLog('Type x,y or @dx,dy')
    return true
  }

  private commandClick(v: View, x: number, y: number) {
    const c = this.cmd!
    if (c.stage === 'height') {
      const base = c.pts.at(-1)!
      const h = this.heightAt(v, x, y, base)
      if (h === null) { this.cb.onLog('Pick the height in Perspective, Front or Right, or type it'); return }
      this.finishHeight(Math.round(h / this.ftf))
      return
    }
    const hp = this.planePoint(v, x, y, c.pts.at(-1))
    if (hp) this.addPoint(hp.p.setZ(0))
  }

  private addPoint(p: THREE.Vector3) {
    const c = this.cmd!
    if (c.name === 'box') {
      c.pts.push(p)
      if (c.stage === 'corner1') { c.stage = 'corner2'; this.cb.onPrompt('Other corner (click, or type length, or @dx,dy):') }
      else { c.stage = 'height'; this.cb.onPrompt(`Height (move the mouse in Perspective, or type metres; snaps to ${this.ftf} m storeys):`) }
    } else {
      if (c.pts.length >= 3 && p.distanceTo(c.pts[0]) < 0.01) { this.finishMassOutline(); return }
      c.pts.push(p)
      this.cb.onPrompt(`Next point (${c.pts.length} so far; Enter or right-click to close):`)
    }
    this.drawDraft(null)
  }

  private finishMassOutline() {
    const c = this.cmd
    if (!c || c.pts.length < 3) { this.cb.onLog('An outline needs at least three points'); return }
    c.stage = 'height'
    this.cb.onPrompt(`Height (move the mouse in Perspective, or type metres; snaps to ${this.ftf} m storeys):`)
    this.drawDraft(null)
  }

  private outline(): Ring {
    const c = this.cmd!
    let pts: [number, number][]
    if (c.name === 'box') {
      const [a, b] = c.pts
      pts = [[a.x, a.y], [b.x, a.y], [b.x, b.y], [a.x, b.y]]
    } else pts = c.pts.map((p) => [p.x, p.y])
    // Counter-clockwise, closed.
    let area = 0
    for (let i = 0; i < pts.length; i++) { const [x1, y1] = pts[i], [x2, y2] = pts[(i + 1) % pts.length]; area += x1 * y2 - x2 * y1 }
    if (area < 0) pts.reverse()
    return [...pts, pts[0]]
  }

  private finishHeight(floors: number) {
    const ring = this.outline()
    const n = Math.max(1, floors)
    const m: VMass = { id: `h${this.nextId++}`, role: 'manual', footprint: [ring], base_m: 0, floors: n, height_m: n * this.ftf, locked: false, created_by: this.cmd!.name }
    this.cmd = null
    this.draftGroup.clear()
    this.snapMarker.visible = false
    this.change(`Add ${m.id}: ${n} storeys`, (ms) => [...ms, m])
    this.select([m.id])
    this.cb.onPrompt('Command:')
  }

  private commandHover(v: View, x: number, y: number) {
    const c = this.cmd!
    if (c.stage === 'height') {
      const h = this.heightAt(v, x, y, c.pts.at(-1)!)
      if (h !== null) { this.drawDraft(null, h); this.cb.onPrompt(`Height ${h.toFixed(1)} m = ${Math.round(h / this.ftf)} storeys (click to accept):`) }
      return
    }
    const hp = this.planePoint(v, x, y, c.pts.at(-1))
    this.snapMarker.visible = !!hp && hp.snap === 'snap'
    if (hp) this.snapMarker.position.copy(hp.p)
    this.drawDraft(hp?.p ?? null)
  }

  private drawDraft(cursor: THREE.Vector3 | null, height?: number) {
    this.draftGroup.clear()
    const c = this.cmd
    if (!c) return
    const mat = new THREE.LineBasicMaterial({ color: COL.draft, depthTest: false })
    let ring: Ring | null = null
    if (c.stage === 'height') ring = this.outline()
    else if (c.name === 'box' && c.pts.length === 1 && cursor) {
      const a = c.pts[0]
      ring = [[a.x, a.y], [cursor.x, a.y], [cursor.x, cursor.y], [a.x, cursor.y], [a.x, a.y]]
    } else if (c.pts.length) {
      ring = [...c.pts.map((p) => [p.x, p.y] as [number, number]), ...(cursor ? [[cursor.x, cursor.y] as [number, number]] : [])]
    }
    if (ring && ring.length >= 2) {
      const l = new THREE.LineSegments(ringLines([ring], 0.03), mat)
      l.renderOrder = 15
      onLayers(l, LAYER_WIRE, LAYER_SHADED)
      this.draftGroup.add(l)
      if (height && c.stage === 'height') {
        const e = new THREE.LineSegments(new THREE.EdgesGeometry(prism([ring], 0, height), 30), mat)
        onLayers(e, LAYER_WIRE, LAYER_SHADED)
        this.draftGroup.add(e)
      }
    }
    this.dirty = true
  }
}
