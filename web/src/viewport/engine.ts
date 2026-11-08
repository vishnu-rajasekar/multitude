// A Rhino-style modelling viewport on three.js. There is no geometry kernel here: masses are plans
// pushed up between two heights, and Shapely on the server does the plan sums.
//
// What makes it feel like Rhino rather than a three.js demo:
//   - four views (Top, Front, Right, Perspective); double-click a title to maximise or restore;
//   - parallel views are wireframe, Perspective is shaded with edges;
//   - right-drag rotates in Perspective and pans in parallel views, Shift+right pans,
//     Ctrl+right zooms, the wheel zooms at the cursor; a right-click without dragging is Enter;
//   - rotating turns about the vertical through the target, then tilts about the view's own
//     horizontal, with no stop at the top, and no easing: the view goes where the hand goes;
//   - arrow keys rotate Perspective and pan parallel views (Shift pans any view), Page Up and
//     Page Down zoom, Home and End step back and forward through view changes;
//   - left-click selects, Shift adds, Ctrl removes; dragging an object moves it; dragging from
//     empty space left-to-right is a window selection, right-to-left a crossing selection;
//     selected objects turn yellow;
//   - a gumball: arrows move, boxes scale, the arc rotates; click a handle instead of dragging it
//     to type an exact value; Alt+drag copies; Ctrl+Shift+click picks one wall to push or pull;
//   - commands that ask for one thing at a time, in the command line, with clickable options;
//     Enter or Space or right-click repeats the last command;
//   - points by click or typed: x,y  @dx,dy  a distance (locks the distance, then pick direction)
//     <angle (locks the angle); w before coordinates means world, not the construction plane;
//   - a construction plane lined up with the lot, a grid to snap to, Ortho, and named object snaps.
// Units are metres, Z is up. World x is east and y is north, the same frame as the backend.
import * as THREE from 'three'
import type { Edit } from '../contract/types'
import { applyLocal, applyLocalModel, clone, newEditId, planArea, ringArea, type P3, type Ring, type VCurve, type VMass } from './edit-local'

export type { Ring, VCurve, VMass } from './edit-local'

export interface SceneData {
  site: Ring[]
  context: { footprint: Ring[]; height_m: number | null }[]
  /** Height drawn for a neighbour whose height is not known, the same one the studies assume. */
  unknownHeight: number
  envelope: { footprint: Ring[]; base_m: number; top_m: number }[]
}
export interface VerbInfo {
  name: string
  multi: boolean
  summary: string
  params: Record<string, { default: number | string; help: string }>
}
/** `key` is the index of the underlined letter in `name`: typing that letter, then Enter or
 * Space, chooses the option, as in Rhino. */
export interface PromptOption { name: string; value: string; key?: number }
export interface PromptView { text: string; options: PromptOption[]; active: boolean }
export type SnapName = 'End' | 'Mid' | 'Cen' | 'Quad' | 'Vertex' | 'Int' | 'Perp' | 'Near'
export interface EngineState {
  grid: boolean; ortho: boolean; osnap: boolean; snaps: SnapName[]; snapSize: number
  cplane: 'lot' | 'world'; plane: string; planar: boolean; maxed: ViewKind | null; walls: boolean
}
export interface Callbacks {
  onSelect: (ids: string[]) => void
  /** A change to keep. The engine already shows it where it can. `done` says if it was accepted. */
  onEdit: (edit: Edit, done?: (accepted: boolean) => void) => void
  onLock: (ids: string[] | 'all', locked: boolean) => void
  onUndo: () => void
  onRedo: () => void
  onPrompt: (p: PromptView) => void
  onLog: (text: string) => void
  onCursor: (p: [number, number, number] | null) => void
  onState: (s: EngineState) => void
  /** Masses while a drag is under way, so numbers can follow the hand. Null when it ends. */
  onLive: (masses: VMass[] | null) => void
  /** What a verb would do, from the server, for the ghost shown while it is being set up. */
  previewVerb: (verb: string, targets: string[], params: Record<string, number | string>) => Promise<VMass[] | null>
  /** What any edit would do, from the server: the ghost of a deformation or a Boolean. */
  previewEdit: (e: Edit) => Promise<VMass[] | null>
}

export type ViewKind = 'top' | 'front' | 'right' | 'perspective'
interface ViewPose { position: THREE.Vector3; up: THREE.Vector3; target: THREE.Vector3; zoom: number }

/** A construction plane: origin and two axes in world metres; the normal is x cross y. */
interface CPlane { name: string; o: THREE.Vector3; x: THREE.Vector3; y: THREE.Vector3 }

interface View {
  kind: ViewKind
  title: string
  camera: THREE.PerspectiveCamera | THREE.OrthographicCamera
  rect: { x: number; y: number; w: number; h: number }
  target: THREE.Vector3
  // Each view has its own construction plane, as in Rhino. Null: the standard plane for its kind
  // (Top and Perspective in plan, Front and Right upright), lined up with the lot or the world.
  cp: CPlane | null
  cpPrev: CPlane[]
}

// What a command asks for next, and what it gets back.
interface Ask {
  prompt: string
  want: 'point' | 'height' | 'pick' | 'enter' | 'face'
  from?: THREE.Vector3 // rubber band start, Ortho and typed @ are relative to this
  elev?: number // height of the plane points are picked on
  options?: PromptOption[]
  optionKinds?: Record<string, 'number' | string[]>
  accept?: 'number' | 'text' // what bare typing means; otherwise a number locks the distance
  allowEnter?: boolean
  bare?: boolean // no grid or object snap: the point only says which way
  base?: THREE.Vector3
  hover?: (p: THREE.Vector3 | null, h?: number) => void
}
type Answer =
  | { t: 'point'; p: THREE.Vector3 }
  | { t: 'number'; v: number }
  | { t: 'text'; s: string }
  | { t: 'option'; name: string; value: string }
  | { t: 'enter' }
  | { t: 'face'; o: THREE.Vector3; x: THREE.Vector3; y: THREE.Vector3; name: string }
type Flow = Generator<Ask, void, Answer>

const THEMES = {
  dark: {
    bg: 0x17171b, gap: 0x0b0b0d, grid: 0x212127, major: 0x2e2e36, xAxis: 0x8f4646, yAxis: 0x46875c,
    wire: 0xe6e6ea, shadedEdge: 0x18181c, fill: 0xe2e2e6, floor: 0xb4b4bc, sel: 0xffd400, selFill: 0xfff0a0,
    hover: 0xffffff, locked: 0x8c8c96, lockedFill: 0x75757e, ctx: 0x3b3b44, ctxFill: 0x2a2a30, site: 0xf2f2f4,
    env: 0x6a97ff, draft: 0xff6a2b, face: 0xff6a2b, hemi: [0xffffff, 0x54545c, 2.3], sun: 1.3,
  },
  light: {
    bg: 0xf1f1f3, gap: 0xc9c9ce, grid: 0xe3e3e7, major: 0xd2d2d8, xAxis: 0xc27a7a, yAxis: 0x79b08f,
    wire: 0x16161a, shadedEdge: 0x16161a, fill: 0xffffff, floor: 0xb9b9c0, sel: 0xe6a800, selFill: 0xffefb0,
    hover: 0x5b5b66, locked: 0x8c8c96, lockedFill: 0xbdbdc4, ctx: 0xbdbdc5, ctxFill: 0xe7e7eb, site: 0x16161a,
    env: 0x1f5fbf, draft: 0xff4800, face: 0xff4800, hemi: [0xffffff, 0x8a8a8a, 2.2], sun: 1.4,
  },
}
export type Theme = keyof typeof THEMES

const LAYER_ALL = 0
const LAYER_SHADED = 1 // Perspective only
const LENS_FOV = 27 // Rhino's 50 mm lens, across the shorter side of a 35 mm frame
const ROTATE_PER_PX = 0.008
const ARROW_ROTATE_PX = 13 // about 6 degrees a press
const ARROW_PAN_PX = 40
const LAYER_WIRE = 2 // parallel views only
const ORTHO_H = 70 // half height of a parallel view in metres at zoom 1
const GUMBALL_PX = 84
const SNAP_PX = 14
const GRID_N = 250
const DIRS8: [string, number][] = [['E', 0], ['NE', 45], ['N', 90], ['NW', 135], ['W', 180], ['SW', 225], ['S', 270], ['SE', 315]]

// Typed names, with what the list under the command line says about each.
export const COMMANDS: [string, string][] = [
  ['Box', 'Two corners, then a height'], ['Line', 'A curve between two points'],
  ['Polyline', 'A curve through points; Enter ends it, Close or the first point closes it'],
  ['Rectangle', 'A closed curve from two corners'], ['Circle', 'A closed curve from a centre and a radius'],
  ['ExtrudeCrv', 'Closed curves pushed up into masses'],
  ['Move', 'From a point to a point'], ['Copy', 'From a point to as many points as you like'],
  ['Rotate', 'Centre, then an angle or two points'], ['Scale', 'Plan scale about a point'],
  ['Scale1', 'Plan scale along one direction'], ['Mirror', 'About a line in plan'],
  ['PushWall', 'Pick one wall, then push or pull it'], ['Storeys', 'Set the storeys of the selection'],
  ['Lift', 'Raise the selection by storeys'], ['Delete', 'Delete the selection'],
  ['BooleanUnion', 'Join touching masses into one, any shape'], ['BooleanDifference', 'Cut some masses out of others, any shape'],
  ['BooleanSplit', 'Split masses where others cross them, keeping both parts'],
  ['Twist', 'Turn objects about an axis, more toward its end'], ['Bend', 'Curve objects along a spine through a point'],
  ['Taper', 'Narrow or widen objects along an axis'], ['Shear', 'Slant objects along a line'],
  ['Array', 'Copies in rows along x, y and up'],
  ['Lock', 'Keep the selection exactly as it is'], ['Unlock', 'Unlock everything'],
  ['Hide', 'Hide the selection'], ['Show', 'Show everything'],
  ['SelAll', 'Select everything'], ['SelCrv', 'Select all curves'], ['SelNone', 'Select nothing'], ['SelLast', 'Select what was just made'], ['Invert', 'Swap selected and not'],
  ['ZE', 'Zoom to everything'], ['ZS', 'Zoom to the selection'],
  ['Top', 'Maximise the Top view'], ['Front', 'Maximise the Front view'], ['Right', 'Maximise the Right view'], ['Perspective', 'Maximise Perspective'],
  ['4View', 'Back to four views'], ['Undo', 'Step back'], ['Redo', 'Step forward'],
  ['Grid', 'Grid snap on or off (F9)'], ['SnapSize', 'Grid size in metres'], ['Ortho', 'Ortho on or off (F8)'], ['Osnap', 'Object snap on or off (F3)'],
  ['CPlane', 'Construction plane of the active view: origin, 3Point, Elevation, Object, World, Lot, Previous'],
  ['Planar', 'Points without a snap stay on a plane through the last point (on or off)'],
  ['UndoView', 'Back to the previous view (Home)'], ['RedoView', 'Forward again (End)'], ['Distance', 'Measure between two points'], ['Area', 'Plan area of the selection'], ['What', 'Describe the selection'],
  ['Help', 'List the commands'],
]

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

function disposeTree(o: THREE.Object3D) {
  o.traverse((c) => {
    const x = c as THREE.Mesh
    x.geometry?.dispose?.()
    const m = x.material as THREE.Material | THREE.Material[] | undefined
    if (Array.isArray(m)) m.forEach((k) => k.dispose())
    else m?.dispose?.()
  })
}

/** One mass as a string: every ring in full (rounded to 1 cm, counter-clockwise, starting at its
 * lowest-left point), base, height, storeys and lock. Equal strings mean the same mass whatever the
 * server did to ring start or direction, so a reply that only confirms an edit redraws nothing. */
function canonRing(r: Ring): string {
  let pts = r.slice(0, -1).map(([x, y]) => [Math.round(x * 100), Math.round(y * 100)])
  let a = 0
  for (let i = 0; i < pts.length; i++) { const [x1, y1] = pts[i], [x2, y2] = pts[(i + 1) % pts.length]; a += x1 * y2 - x2 * y1 }
  if (a < 0) pts = pts.reverse()
  let k = 0
  for (let i = 1; i < pts.length; i++) if (pts[i][0] < pts[k][0] || (pts[i][0] === pts[k][0] && pts[i][1] < pts[k][1])) k = i
  return [...pts.slice(k), ...pts.slice(0, k)].map((p) => p.join(',')).join(';')
}

function massKey(m: VMass): string {
  return [m.floors, m.base_m.toFixed(2), m.height_m.toFixed(2), m.locked ? 'L' : '',
    canonRing(m.footprint[0]), ...m.footprint.slice(1).map(canonRing).sort(), solidKey(m)].join('|')
}

/** A short fingerprint of a solid's mesh, so a changed shape is redrawn. */
function solidKey(m: VMass): string {
  if (!m.solid) return ''
  let h = 0
  m.solid.vertices.forEach(([x, y, z], i) => { h = (h + (x * 73.1 + y * 37.7 + z * 19.3) * ((i % 97) + 1)) % 1e9 })
  return `${m.solid.vertices.length}:${m.solid.triangles.length}:${h.toFixed(3)}`
}

/** The shape of a mass: a plan pushed up, or its closed mesh (v1.0.1). */
export function massGeometry(m: VMass): THREE.BufferGeometry {
  if (!m.solid) return prism(m.footprint, m.base_m, m.height_m)
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.Float32BufferAttribute(m.solid.vertices.flat(), 3))
  g.setIndex(m.solid.triangles.flat())
  const flat = g.toNonIndexed() // flat faces, as a massing model reads
  flat.computeVertexNormals()
  return flat
}

/** Where horizontal planes cut a solid: segments for the storey lines of a sloped mass. */
function sliceLines(m: VMass, zs: number[]): number[] {
  const out: number[] = []
  if (!m.solid) return out
  const v = m.solid.vertices
  for (const z of zs) {
    for (const [a, b, c] of m.solid.triangles) {
      const pts: number[][] = []
      for (const [i, j] of [[a, b], [b, c], [c, a]]) {
        const p = v[i], q = v[j]
        if ((p[2] - z) * (q[2] - z) < 0) {
          const t = (z - p[2]) / (q[2] - p[2])
          pts.push([p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t, z])
        }
      }
      if (pts.length === 2) out.push(...pts[0], ...pts[1])
    }
  }
  return out
}

interface MassView { key: string; group: THREE.Group; mesh: THREE.Mesh; fill: THREE.MeshLambertMaterial; wire: THREE.LineBasicMaterial; edge: THREE.LineBasicMaterial; floors: THREE.LineBasicMaterial; edges: THREE.BufferGeometry }
interface SubPick { id: string; kind: 'wall' | 'top'; mid: THREE.Vector3; normal: THREE.Vector3; a: THREE.Vector3; b: THREE.Vector3 }
interface SnapPoint { p: THREE.Vector3; kind: SnapName }
interface Seg { a: THREE.Vector3; b: THREE.Vector3 }

export class Engine {
  private renderer: THREE.WebGLRenderer
  private scene = new THREE.Scene()
  private views: View[] = []
  private maxed: ViewKind | null = null
  private active: View | null = null
  private massGroup = new THREE.Group()
  private ctxGroup = new THREE.Group()
  private draftGroup = new THREE.Group()
  private ghostGroup = new THREE.Group()
  private subGroup = new THREE.Group()
  private gumball = new THREE.Group()
  private gridGroup = new THREE.Group()
  private gridMinor: THREE.LineSegments | null = null
  private snapMarker: THREE.Mesh
  private hemi: THREE.HemisphereLight
  private fog = new THREE.Fog(0x000000, 100, 1000)
  private sun: THREE.DirectionalLight
  private masses: VMass[] = []
  // Curves kept in the model, as in Rhino (v1.0.1). Drawn in every view, picked by their lines.
  private curves: VCurve[] = []
  private curveGroup = new THREE.Group()
  private curveViews = new Map<string, { key: string; line: THREE.Line; mat: THREE.LineBasicMaterial }>()
  private viewsById = new Map<string, MassView>()
  private selected = new Set<string>()
  private hidden = new Set<string>()
  private hoverId: string | null = null
  private sub: SubPick | null = null
  private ftf = 3
  private siteRing: Ring = []
  private sceneData: SceneData | null = null
  private snapCache: { points: SnapPoint[]; segs: Seg[] } | null = null
  private dirty = true
  private raf = 0
  private drag: null | { mode: string; [k: string]: unknown } = null
  private flow: Flow | null = null
  // In-command Undo (Rhino): the answers given so far, and how many model changes each one made.
  // Undo drops the last answer, takes back what it changed, and plays the rest again quietly.
  private flowMake: (() => Flow) | null = null
  private flowAnswers: Answer[] = []
  private flowEmits: number[] = []
  private replaying = false
  private emitCount = 0
  private ask: Ask | null = null
  private optPending: string | null = null
  private promptOptions: PromptOption[] = []
  private lock: { dist?: number; angle?: number } = {}
  private lastCommand = ''
  private lastMade: string[] = []
  private verbs: VerbInfo[] = []
  private boxEl: HTMLDivElement
  private snapEl: HTMLDivElement
  private northEl: HTMLDivElement
  private titles: HTMLDivElement[] = []
  private nextId = 1
  private cpAngle = 0
  private cpOrigin = new THREE.Vector3()
  private cpMode: 'lot' | 'world' = 'lot'
  // Points picked without a snap after the first stay on a plane through the last point, parallel
  // to the construction plane (Rhino's Planar mode). On, as Multitude always behaved; Rhino starts
  // with it off. Kept on until the designer says which they want.
  private planar = false // Rhino starts with Planar off
  private theme: Theme = 'dark'
  private ghostTicket = 0
  private ghostTimer = 0
  private shift = false
  private viewPast: ViewPose[][] = []
  private viewFuture: ViewPose[][] = []
  private lastWheelPose = 0
  private subWaiting = false
  gridSnap = true
  ortho = false
  osnap = true
  snapSize = 1
  snaps = new Set<SnapName>(['End', 'Mid', 'Cen', 'Int'])

  private host: HTMLElement
  private cb: Callbacks

  constructor(host: HTMLElement, cb: Callbacks, theme: Theme = 'dark') {
    this.host = host
    this.cb = cb
    this.theme = theme
    this.renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    this.renderer.setScissorTest(true)
    this.renderer.domElement.className = 'vp-canvas'
    host.appendChild(this.renderer.domElement)
    const c = THEMES[theme]
    this.hemi = new THREE.HemisphereLight(c.hemi[0], c.hemi[1], c.hemi[2])
    this.sun = new THREE.DirectionalLight(0xffffff, c.sun)
    this.sun.position.set(-60, -100, 160)
    this.scene.add(this.hemi, this.sun, this.gridGroup, this.ctxGroup, this.massGroup, this.curveGroup, this.draftGroup, this.ghostGroup, this.subGroup, this.gumball)
    this.snapMarker = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial({ color: c.draft, depthTest: false }))
    this.snapMarker.renderOrder = 30
    this.snapMarker.visible = false
    this.scene.add(this.snapMarker)
    this.buildGrid()
    this.buildViews()
    this.boxEl = this.overlay('vp-window')
    this.snapEl = this.overlay('vp-snap')
    this.northEl = this.overlay('vp-north')
    this.northEl.innerHTML = '<svg viewBox="0 0 24 24" width="24" height="24"><path d="M12 3l4 10h-8z" fill="currentColor"/><path d="M12 13v8" stroke="currentColor"/></svg><span>N</span>'
    const el = this.renderer.domElement
    el.addEventListener('pointerdown', this.onDown)
    el.addEventListener('pointermove', this.onMove)
    el.addEventListener('pointerup', this.onUp)
    el.addEventListener('pointerleave', this.onLeave)
    el.addEventListener('wheel', this.onWheel, { passive: false })
    el.addEventListener('contextmenu', (e) => e.preventDefault())
    el.addEventListener('dblclick', this.onDbl)
    window.addEventListener('keydown', this.onKey)
    window.addEventListener('keyup', this.onKeyUp)
    // Drawn in the same frame as the new size. Resizing clears the canvas, so waiting for the next
    // frame flashes an empty view each time a tray folds.
    new ResizeObserver(() => { this.layout(); if (this.host.clientWidth && this.host.clientHeight) this.render() }).observe(host)
    this.layout()
    ;(window as unknown as { __multitude?: Engine }).__multitude = this // for the browser check
    const loop = () => { if (this.dirty) this.render(); this.raf = requestAnimationFrame(loop) }
    loop()
  }

  private overlay(cls: string) {
    const d = document.createElement('div')
    d.className = cls
    this.host.appendChild(d)
    return d
  }

  dispose() {
    cancelAnimationFrame(this.raf)
    window.removeEventListener('keydown', this.onKey)
    window.removeEventListener('keyup', this.onKeyUp)
    disposeTree(this.scene)
    this.renderer.dispose()
    this.host.innerHTML = ''
  }

  private get col() { return THEMES[this.theme] }

  setTheme(t: Theme) {
    if (t === this.theme) return
    this.theme = t
    const c = this.col
    this.hemi.color.setHex(c.hemi[0]); this.hemi.groundColor.setHex(c.hemi[1]); this.hemi.intensity = c.hemi[2]
    this.sun.intensity = c.sun
    ;(this.snapMarker.material as THREE.MeshBasicMaterial).color.setHex(c.draft)
    this.buildGrid()
    if (this.sceneData) this.buildContext(this.sceneData)
    this.clearMassViews()
    this.syncMasses()
    this.dirty = true
  }

  // ---------------------------------------------------------------- scene

  setFloorHeight(ftf: number) { this.ftf = ftf }
  setVerbs(v: VerbInfo[]) { this.verbs = v }
  commandNames(): [string, string][] {
    const seen = new Set(COMMANDS.map(([n]) => n.toLowerCase()))
    return [...COMMANDS, ...this.verbs.filter((v) => !seen.has(v.name)).map((v) => [v.name[0].toUpperCase() + v.name.slice(1), v.summary] as [string, string])]
  }

  private buildContext(d: SceneData) {
    disposeTree(this.ctxGroup)
    this.ctxGroup.clear()
    const c = this.col
    const edgeMat = new THREE.LineBasicMaterial({ color: c.ctx })
    const fillMat = new THREE.MeshLambertMaterial({ color: c.ctxFill })
    for (const b of d.context) {
      const g = prism(b.footprint, 0, b.height_m ?? d.unknownHeight)
      const mesh = new THREE.Mesh(g, fillMat)
      onLayers(mesh, LAYER_SHADED)
      const edges = new THREE.LineSegments(new THREE.EdgesGeometry(g, 30), edgeMat)
      onLayers(edges, LAYER_ALL)
      this.ctxGroup.add(mesh, edges)
    }
    const site = new THREE.LineSegments(ringLines(d.site, 0.02), new THREE.LineBasicMaterial({ color: c.site }))
    onLayers(site, LAYER_ALL)
    this.ctxGroup.add(site)
    const envMat = new THREE.LineDashedMaterial({ color: c.env, dashSize: 0.8, gapSize: 0.6 })
    for (const t of d.envelope) {
      const e = new THREE.LineSegments(new THREE.EdgesGeometry(prism(t.footprint, t.base_m, t.top_m - t.base_m), 30), envMat)
      e.computeLineDistances()
      onLayers(e, LAYER_ALL)
      this.ctxGroup.add(e)
    }
  }

  setScene(d: SceneData) {
    this.sceneData = d
    this.siteRing = d.site[0]
    this.buildContext(d)
    this.setCPlane(this.cpMode)
    this.snapCache = null
    this.zoomExtents()
  }

  /** Replace the masses (a server reply, a preview). Only masses that really changed are redrawn,
   * and the selection follows: if a verb split a selected mass, its pieces are selected instead. */
  setMasses(ms: VMass[]) {
    // A reply landing in the middle of a gumball drag would snatch the masses from under the hand.
    if (this.drag && String(this.drag.mode).match(/^(move|scale|rotate)/)) { this.heldMasses = ms; return }
    const known = new Set([...ms.map((m) => m.id), ...this.curves.map((c) => c.id)])
    const was = [...this.selected]
    let changed = false
    for (const id of was) {
      if (known.has(id)) continue
      this.selected.delete(id)
      changed = true
      for (const m of ms) if (m.id.startsWith(`${id}.`) && !m.locked) this.selected.add(m.id)
    }
    this.masses = clone(ms)
    for (const m of ms) {
      const n = Number(m.id.replace(/\D/g, ''))
      if (m.id.startsWith('h') && n >= this.nextId) this.nextId = n + 1
    }
    if (this.sub && !known.has(this.sub.id)) this.clearSub()
    this.syncMasses()
    if (changed) this.cb.onSelect([...this.selected])
  }

  select(ids: string[]) {
    this.selected = new Set(ids.filter((id) => this.masses.some((m) => m.id === id && !m.locked) || this.curves.some((c) => c.id === id)))
    this.clearSub()
    this.syncMasses()
    this.syncCurves()
    this.cb.onSelect([...this.selected])
  }

  /** Replace the curves (a server reply). The selection keeps only what still exists. */
  setCurves(cs: VCurve[]) {
    if (this.drag && String(this.drag.mode).match(/^(move|scale|rotate)/)) return
    this.curves = clone(cs)
    for (const c of cs) {
      const n = Number(c.id.replace(/\D/g, ''))
      if (c.id.startsWith('h') && n >= this.nextId) this.nextId = n + 1
    }
    const known = new Set([...this.masses.map((m) => m.id), ...cs.map((c) => c.id)])
    const before = this.selected.size
    for (const id of [...this.selected]) if (!known.has(id)) this.selected.delete(id)
    this.syncCurves()
    if (this.selected.size !== before) this.cb.onSelect([...this.selected])
  }

  private syncCurves() {
    const seen = new Set<string>()
    for (const c of this.curves) {
      seen.add(c.id)
      const key = JSON.stringify([c.points, c.closed])
      let v = this.curveViews.get(c.id)
      if (!v || v.key !== key) {
        if (v) { disposeTree(v.line); this.curveGroup.remove(v.line) }
        const g = new THREE.BufferGeometry().setFromPoints(c.points.map((q) => new THREE.Vector3(q[0], q[1], q[2])))
        const mat = new THREE.LineBasicMaterial({ color: this.col.wire })
        const line = c.closed ? new THREE.LineLoop(g, mat) : new THREE.Line(g, mat)
        line.userData.id = c.id
        line.renderOrder = 5
        onLayers(line, LAYER_ALL)
        this.curveGroup.add(line)
        v = { key, line, mat }
        this.curveViews.set(c.id, v)
        this.snapCache = null
      }
      const sel = this.selected.has(c.id)
      v.mat.color.setHex(sel ? this.col.sel : this.hoverId === c.id ? this.col.draft : this.col.wire)
      v.line.visible = !this.hidden.has(c.id)
    }
    for (const [id, v] of this.curveViews) {
      if (!seen.has(id)) { disposeTree(v.line); this.curveGroup.remove(v.line); this.curveViews.delete(id); this.snapCache = null }
    }
    this.dirty = true
  }

  /** The curve whose line passes nearest the cursor on screen, within 8 pixels. */
  private pickCurve(v: View, x: number, y: number): string | null {
    let best: string | null = null, bd = 8
    for (const c of this.curves) {
      if (this.hidden.has(c.id)) continue
      const pts = c.points.map((q) => this.screenOf(v, new THREE.Vector3(q[0], q[1], q[2])))
      const n = c.closed ? pts.length : pts.length - 1
      for (let i = 0; i < n; i++) {
        const d = distToSeg(x, y, pts[i], pts[(i + 1) % pts.length])
        if (d < bd) { bd = d; best = c.id }
      }
    }
    return best
  }

  getSelected() { return [...this.selected] }

  /** The sums this viewport shows before the server answers, for the browser check to compare. */
  localResult(masses: VMass[], edit: Edit, ftf: number) { return applyLocal(masses, edit, ftf) }
  /** Where a view's camera is, and the screen point at its centre. For the browser check. */
  cameraState(kind: ViewKind) {
    const v = this.views.find((k) => k.kind === kind)!
    const xyz = (p: THREE.Vector3) => [p.x, p.y, p.z]
    return {
      position: xyz(v.camera.position), target: xyz(v.target), up: xyz(v.camera.up),
      zoom: v.camera instanceof THREE.OrthographicCamera ? v.camera.zoom : 1,
      centre: [v.rect.x + v.rect.w / 2, v.rect.y + v.rect.h / 2],
    }
  }

  /** Where things are on screen, for the browser check to aim its mouse. */
  probe(kind: ViewKind, handle: 'x' | 'y' | 'z' | 'origin' | 'sub' | [number, number, number], along = 0.75): [number, number] | null {
    const v = this.views.find((k) => k.kind === kind)
    if (!v || v.rect.w <= 0) return null
    v.camera.updateMatrixWorld()
    const o = this.gumball.position
    const size = this.pxSize(v, o) * GUMBALL_PX
    if (Array.isArray(handle)) return this.screenOf(v, new THREE.Vector3(...handle))
    if (handle === 'origin') return this.screenOf(v, o)
    if (handle === 'sub') return this.sub ? this.screenOf(v, o.clone().add(this.sub.normal.clone().multiplyScalar(size * along))) : null
    const axis = handle === 'x' ? this.cpX : handle === 'y' ? this.cpY : new THREE.Vector3(0, 0, 1)
    return this.screenOf(v, o.clone().add(axis.multiplyScalar(size * along)))
  }

  private clearMassViews() {
    for (const v of this.viewsById.values()) { disposeTree(v.group); this.massGroup.remove(v.group) }
    this.viewsById.clear()
  }

  private makeMassView(m: VMass, key: string): MassView {
    const c = this.col
    const g = massGeometry(m)
    const fill = new THREE.MeshLambertMaterial({ color: c.fill })
    const mesh = new THREE.Mesh(g, fill)
    mesh.userData.id = m.id
    onLayers(mesh, LAYER_SHADED)
    const edgeGeo = new THREE.EdgesGeometry(g, 30)
    const wire = new THREE.LineBasicMaterial({ color: c.wire })
    const edge = new THREE.LineBasicMaterial({ color: c.shadedEdge })
    const wireLines = new THREE.LineSegments(edgeGeo, wire)
    onLayers(wireLines, LAYER_WIRE)
    const shadedLines = new THREE.LineSegments(edgeGeo.clone(), edge)
    onLayers(shadedLines, LAYER_SHADED)
    const floors = new THREE.LineBasicMaterial({ color: c.floor })
    const group = new THREE.Group()
    group.add(mesh, wireLines, shadedLines)
    // Storey lines at every floor, so storeys read like a massing model.
    const levels = Array.from({ length: Math.max(0, m.floors - 1) }, (_, k) => m.base_m + (m.height_m / m.floors) * (k + 1))
    if (m.solid) {
      const l = new THREE.LineSegments(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(sliceLines(m, levels), 3)), floors)
      onLayers(l, LAYER_SHADED)
      group.add(l)
    } else for (const z of levels) {
      const l = new THREE.LineSegments(ringLines(m.footprint, z), floors)
      onLayers(l, LAYER_SHADED)
      group.add(l)
    }
    this.massGroup.add(group)
    return { key, group, mesh, fill, wire, edge, floors, edges: edgeGeo }
  }

  private paintMass(m: VMass, v: MassView) {
    const c = this.col
    const sel = this.selected.has(m.id)
    const hover = this.hoverId === m.id && !sel
    v.fill.color.setHex(sel ? c.selFill : m.locked ? c.lockedFill : c.fill)
    v.wire.color.setHex(sel ? c.sel : m.locked ? c.locked : hover ? c.hover : c.wire)
    v.edge.color.setHex(sel ? c.sel : hover ? c.draft : m.locked ? c.locked : c.shadedEdge)
    v.floors.color.setHex(sel ? c.sel : c.floor)
    v.group.visible = !this.hidden.has(m.id)
  }

  private syncMasses() {
    const seen = new Set<string>()
    for (const m of this.masses) {
      seen.add(m.id)
      const key = massKey(m)
      let v = this.viewsById.get(m.id)
      if (!v || v.key !== key) {
        if (v) { disposeTree(v.group); this.massGroup.remove(v.group) }
        v = this.makeMassView(m, key)
        this.viewsById.set(m.id, v)
        this.snapCache = null
      }
      this.paintMass(m, v)
    }
    for (const [id, v] of this.viewsById) {
      if (!seen.has(id)) { disposeTree(v.group); this.massGroup.remove(v.group); this.viewsById.delete(id); this.snapCache = null }
    }
    this.buildGumball()
    this.dirty = true
  }

  private setHover(id: string | null) {
    if (id === this.hoverId) return
    const old = this.hoverId
    this.hoverId = id
    for (const x of [old, id]) {
      const m = this.masses.find((k) => k.id === x), v = x ? this.viewsById.get(x) : null
      if (m && v) this.paintMass(m, v)
    }
    if ([old, id].some((x) => x && this.curveViews.has(x))) this.syncCurves()
    this.dirty = true
  }

  // ---------------------------------------------------------------- grid and construction plane

  private buildGrid() {
    disposeTree(this.gridGroup)
    this.gridGroup.clear()
    const c = this.col
    const s = this.snapSize
    const every = Math.max(s, 1) // never finer than a metre on screen, however fine the snap
    const pts: number[] = [], major: number[] = []
    const n = Math.floor(GRID_N / every)
    for (let i = -n; i <= n; i++) {
      if (i === 0) continue
      const v = i * every
      ;(i % 5 === 0 ? major : pts).push(-GRID_N, v, 0, GRID_N, v, 0, v, -GRID_N, 0, v, GRID_N, 0)
    }
    const mk = (a: number[], col: number) => {
      // The grid is drawn first and writes no depth, so curves and edges lying on it always show
      // in front of it, as in Rhino. Masses drawn later still hide it.
      const l = new THREE.LineSegments(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(a, 3)), new THREE.LineBasicMaterial({ color: col, depthWrite: false }))
      l.renderOrder = -10
      onLayers(l, LAYER_ALL)
      return l
    }
    this.gridMinor = mk(pts, c.grid)
    this.gridGroup.add(this.gridMinor, mk(major, c.major), mk([0, 0, 0, GRID_N, 0, 0], c.xAxis), mk([0, 0, 0, 0, GRID_N, 0], c.yAxis))
    this.placeGrid()
    this.dirty = true
  }

  private placeGrid() {
    this.gridGroup.position.copy(this.cpOrigin)
    this.gridGroup.rotation.z = this.cpAngle
  }

  private get cpX() { return new THREE.Vector3(Math.cos(this.cpAngle), Math.sin(this.cpAngle), 0) }
  private get cpY() { return new THREE.Vector3(-Math.sin(this.cpAngle), Math.cos(this.cpAngle), 0) }

  /** World to the plan frame lined up with the lot (or the world): masses are drawn in it. */
  private toBase(p: THREE.Vector3): THREE.Vector3 {
    const d = p.clone().sub(this.cpOrigin)
    return new THREE.Vector3(d.dot(this.cpX), d.dot(this.cpY), p.z)
  }

  private fromBase(x: number, y: number, z = 0): THREE.Vector3 {
    return this.cpOrigin.clone().add(this.cpX.multiplyScalar(x)).add(this.cpY.multiplyScalar(y)).setZ(z)
  }

  /** The standard plane of a view, from the lot (or world) frame. */
  private stdCP(kind: ViewKind, frame?: { o: THREE.Vector3; x: THREE.Vector3; y: THREE.Vector3; name: string }): CPlane {
    const f = frame ?? { o: this.cpOrigin.clone(), x: this.cpX, y: this.cpY, name: this.cpMode === 'lot' ? 'Lot' : 'World' }
    const up = new THREE.Vector3(0, 0, 1)
    if (kind === 'front') return { name: `${f.name} Front`, o: f.o.clone(), x: f.x.clone(), y: up }
    if (kind === 'right') return { name: `${f.name} Right`, o: f.o.clone(), x: f.y.clone(), y: up }
    return { name: `${f.name} Top`, o: f.o.clone(), x: f.x.clone(), y: f.y.clone() }
  }

  private cpOf(v: View | null): CPlane {
    const k = v ?? this.views[1]
    return k.cp ?? this.stdCP(k.kind)
  }

  private static normal(cp: CPlane) { return cp.x.clone().cross(cp.y).normalize() }
  private static flat(cp: CPlane) { return Math.abs(Engine.normal(cp).z) > 1 - 1e-9 }

  /** World to the active view's construction plane: x and y on it, z along its normal. */
  toCP(p: THREE.Vector3): THREE.Vector3 {
    const cp = this.cpOf(this.active)
    const d = p.clone().sub(cp.o)
    return new THREE.Vector3(d.dot(cp.x), d.dot(cp.y), d.dot(Engine.normal(cp)))
  }

  fromCP(x: number, y: number, z = 0): THREE.Vector3 {
    const cp = this.cpOf(this.active)
    return cp.o.clone().add(cp.x.clone().multiplyScalar(x)).add(cp.y.clone().multiplyScalar(y)).add(Engine.normal(cp).multiplyScalar(z))
  }

  /** Line the grid and the parallel views up with the lot's longest side, or with the world.
   * New York lots are rarely square to north, so a world grid would be useless for snapping. */
  setCPlane(mode: 'lot' | 'world') {
    this.cpMode = mode
    const f = this.frameFor(mode)
    this.cpAngle = f.angle
    this.cpOrigin.copy(f.o)
    for (const v of this.views) { if (v.cp) { v.cpPrev.push(v.cp); v.cp = null } }
    this.placeGrid()
    for (const v of this.views) if (v.kind !== 'perspective') this.placeCamera(v)
    this.buildGumball()
    this.pushState()
    this.dirty = true
  }

  /** The plan frame for a mode. Lot: x along the lot's longest side (kept within 45 degrees of east),
   * origin at the lot corner nearest the south-west in those axes, so x,y count into the lot. World:
   * world axes, origin at the lot's centre rounded to the metre. */
  private frameFor(mode: 'lot' | 'world'): { angle: number; o: THREE.Vector3 } {
    const r = this.siteRing
    if (mode === 'lot' && r.length > 1) {
      let best = 0, bi = 0
      for (let i = 0; i < r.length - 1; i++) {
        const L = Math.hypot(r[i + 1][0] - r[i][0], r[i + 1][1] - r[i][1])
        if (L > best) { best = L; bi = i }
      }
      let a = Math.atan2(r[bi + 1][1] - r[bi][1], r[bi + 1][0] - r[bi][0])
      while (a > Math.PI / 4) a -= Math.PI / 2
      while (a <= -Math.PI / 4) a += Math.PI / 2
      const ca = Math.cos(a), sa = Math.sin(a)
      let minU = Infinity, minV = Infinity
      for (const [x, y] of r) { minU = Math.min(minU, x * ca + y * sa); minV = Math.min(minV, -x * sa + y * ca) }
      return { angle: a, o: new THREE.Vector3(minU * ca - minV * sa, minU * sa + minV * ca, 0) }
    }
    if (r.length) { const c = this.ringCentre(r); return { angle: 0, o: new THREE.Vector3(Math.round(c.x), Math.round(c.y), 0) } }
    return { angle: 0, o: new THREE.Vector3() }
  }

  /** The lot's own frame, whatever the status bar's mode. */
  private lotFrame() {
    const f = this.frameFor('lot')
    return { o: f.o, x: new THREE.Vector3(Math.cos(f.angle), Math.sin(f.angle), 0), y: new THREE.Vector3(-Math.sin(f.angle), Math.cos(f.angle), 0), name: 'Lot' }
  }

  /** Set the active view's plane, as Rhino's CPlane does, keeping the old one for Previous. */
  private setViewCP(v: View, cp: CPlane | null) {
    v.cpPrev.push(this.cpOf(v))
    if (v.cpPrev.length > 20) v.cpPrev.shift()
    v.cp = cp
    this.snapCache = null
    this.pushState()
    this.dirty = true
    this.cb.onLog(`Construction plane of ${v.title}: ${this.cpOf(v).name}`)
  }

  setSnapSize(s: number) {
    if (!(s > 0)) return
    this.snapSize = s
    this.buildGrid()
    this.pushState()
  }

  private ringCentre(r: Ring): THREE.Vector3 {
    let x = 0, y = 0
    const n = Math.max(1, r.length - 1)
    for (let i = 0; i < n; i++) { x += r[i][0]; y += r[i][1] }
    return new THREE.Vector3(x / n, y / n, 0)
  }

  private pushState() {
    this.cb.onState({ grid: this.gridSnap, ortho: this.ortho, osnap: this.osnap, snaps: [...this.snaps], snapSize: this.snapSize, cplane: this.cpMode, plane: this.cpOf(this.active).name, planar: this.planar, maxed: this.maxed, walls: !!this.sub })
  }

  toggleSnap(name: SnapName) {
    if (this.snaps.has(name)) this.snaps.delete(name); else this.snaps.add(name)
    this.pushState()
  }

  // ---------------------------------------------------------------- views

  private buildViews() {
    const mk = (kind: ViewKind, title: string): View => {
      const camera = kind === 'perspective' ? new THREE.PerspectiveCamera(LENS_FOV, 1, 0.5, 4000) : new THREE.OrthographicCamera(-1, 1, 1, -1, -2000, 4000)
      camera.up.set(0, 0, 1)
      camera.layers.disableAll()
      camera.layers.enable(LAYER_ALL)
      camera.layers.enable(kind === 'perspective' ? LAYER_SHADED : LAYER_WIRE)
      return { kind, title, camera, rect: { x: 0, y: 0, w: 1, h: 1 }, target: new THREE.Vector3(), cp: null, cpPrev: [] }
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
    if (v.kind === 'top') { c.up.copy(this.cpY); c.position.set(t.x, t.y, t.z + 1000) }
    else if (v.kind === 'front') { c.up.set(0, 0, 1); c.position.copy(t).add(this.cpY.multiplyScalar(-1000)) }
    else if (v.kind === 'right') { c.up.set(0, 0, 1); c.position.copy(t).add(this.cpX.multiplyScalar(1000)) }
    c.lookAt(t)
    c.updateMatrixWorld()
  }

  /** Fit a box of points in every view (ZE), or only the active one when asked (ZS). */
  private fit(box: THREE.Box3, only?: View) {
    if (box.isEmpty()) return
    const c = box.getCenter(new THREE.Vector3())
    const size = box.getSize(new THREE.Vector3())
    for (const v of this.views) {
      if (only && v !== only) continue
      // Keep the way Perspective is looking, once there is one.
      const dir = v.camera.position.clone().sub(v.target)
      v.target.copy(c)
      if (v.camera instanceof THREE.PerspectiveCamera) {
        const r = Math.max(10, size.length() / 2)
        const d = dir.lengthSq() > 1 ? dir.normalize() : new THREE.Vector3(-0.5, -0.72, 0.5).normalize()
        const fov = (v.camera.fov * Math.PI) / 360
        v.camera.position.copy(c).add(d.multiplyScalar(r / Math.sin(fov) * 1.05))
        v.camera.lookAt(c)
      } else {
        const aspect = Math.max(0.2, v.rect.w / Math.max(1, v.rect.h))
        const across = v.kind === 'top' ? Math.hypot(size.x, size.y) : Math.hypot(size.x, size.y)
        const high = v.kind === 'top' ? Math.hypot(size.x, size.y) : size.z
        const half = Math.max(across / 2 / aspect, high / 2, 8)
        ;(v.camera as THREE.OrthographicCamera).zoom = ORTHO_H / (half * 1.25)
        v.camera.updateProjectionMatrix()
        this.placeCamera(v)
      }
    }
    this.dirty = true
  }

  zoomExtents() {
    const box = new THREE.Box3()
    for (const [x, y] of this.siteRing) box.expandByPoint(new THREE.Vector3(x, y, 0))
    for (const m of this.masses) {
      for (const [x, y] of m.footprint[0]) {
        box.expandByPoint(new THREE.Vector3(x, y, m.base_m))
        box.expandByPoint(new THREE.Vector3(x, y, m.base_m + m.height_m))
      }
    }
    if (box.getSize(new THREE.Vector3()).z < 6) box.expandByPoint(new THREE.Vector3(box.min.x, box.min.y, 15))
    this.fit(box)
  }

  private zoomSelected() {
    const box = new THREE.Box3()
    for (const m of this.masses.filter((k) => this.selected.has(k.id))) {
      for (const [x, y] of m.footprint[0]) {
        box.expandByPoint(new THREE.Vector3(x, y, m.base_m))
        box.expandByPoint(new THREE.Vector3(x, y, m.base_m + m.height_m))
      }
    }
    this.fit(box, this.active ?? undefined)
  }

  toggleMax(kind: ViewKind) {
    this.maxed = this.maxed === kind ? null : kind
    this.activate()
    this.layout()
    this.pushState()
  }

  /** The active view is always one on screen: keys act on it, and a hidden view has no size. */
  private activate() {
    if (this.maxed) this.active = this.views.find((v) => v.kind === this.maxed) ?? this.active
  }

  setMax(kind: ViewKind | null) {
    this.maxed = kind
    this.activate()
    this.layout()
    this.pushState()
  }

  private layout() {
    const W = this.host.clientWidth, H = this.host.clientHeight
    if (!W || !H) return
    this.renderer.setSize(W, H)
    const gap = 1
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
      t.style.left = `${v.rect.x + 8}px`
      t.style.top = `${v.rect.y + 8}px`
      t.classList.toggle('on', this.active === v)
    })
    this.placeNorth()
    this.dirty = true
  }

  private placeNorth() {
    const top = this.views[0]
    this.northEl.style.display = top.rect.w > 0 ? 'block' : 'none'
    this.northEl.style.left = `${top.rect.x + top.rect.w - 38}px`
    this.northEl.style.top = `${top.rect.y + 40}px`
    this.northEl.querySelector('svg')!.style.transform = `rotate(${(this.cpAngle * 180) / Math.PI}deg)`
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
    const c = this.col
    this.renderer.setScissorTest(false)
    this.renderer.setClearColor(c.gap)
    this.renderer.clear()
    this.renderer.setScissorTest(true)
    for (const v of this.views) {
      if (v.rect.w <= 0) continue
      const { x, y, w, h } = v.rect
      this.renderer.setViewport(x, H - y - h, w, h)
      this.renderer.setScissor(x, H - y - h, w, h)
      this.renderer.setClearColor(c.bg)
      this.renderer.clear()
      this.gumball.scale.setScalar(this.pxSize(v, this.gumball.position) * GUMBALL_PX)
      this.snapMarker.scale.setScalar(this.pxSize(v, this.snapMarker.position) * 7)
      // Fine lines that would blur together at this zoom are left out for this view.
      if (this.gridMinor) this.gridMinor.visible = Math.max(this.snapSize, 1) / this.pxSize(v, v.target) >= 5
      const cp = this.cpOf(v)
      this.gridGroup.matrixAutoUpdate = false
      this.gridGroup.matrix.makeBasis(cp.x, cp.y, Engine.normal(cp)).setPosition(cp.o)
      this.gridGroup.updateMatrixWorld(true)
      // Perspective fades into the background with distance, so far grid lines do not shimmer.
      if (v.kind === 'perspective') {
        const d = v.camera.position.distanceTo(v.target)
        this.fog.color.setHex(c.bg)
        this.fog.near = d * 1.15
        this.fog.far = d * 2.9
        this.scene.fog = this.fog
      } else this.scene.fog = null
      this.renderer.render(this.scene, v.camera)
    }
  }

  private screenOf(v: View, p: THREE.Vector3): [number, number] {
    const q = p.clone().project(v.camera)
    return [v.rect.x + ((q.x + 1) / 2) * v.rect.w, v.rect.y + ((1 - q.y) / 2) * v.rect.h]
  }

  // ---------------------------------------------------------------- gumball

  private buildGumball() {
    disposeTree(this.gumball)
    this.gumball.clear()
    const sel = this.masses.filter((m) => this.selected.has(m.id) && !this.hidden.has(m.id))
    this.gumball.visible = (sel.length > 0 || !!this.sub) && !this.flow && !this.subWaiting
    this.gumball.rotation.z = 0
    if (!this.gumball.visible) return
    const mat = (c: number) => new THREE.MeshBasicMaterial({ color: c, depthTest: false, transparent: true })
    const arrow = (dir: THREE.Vector3, color: number, name: string, scaleBox = true) => {
      const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir)
      const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.009, 0.009, 0.85, 6), mat(color))
      shaft.position.copy(dir.clone().multiplyScalar(0.425)); shaft.quaternion.copy(q)
      const cone = new THREE.Mesh(new THREE.ConeGeometry(0.042, 0.15, 14), mat(color))
      cone.position.copy(dir.clone().multiplyScalar(0.92)); cone.quaternion.copy(q)
      const hit = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, 1.0, 6), new THREE.MeshBasicMaterial({ visible: false }))
      hit.position.copy(dir.clone().multiplyScalar(0.55)); hit.quaternion.copy(q)
      hit.userData.handle = `move-${name}`
      this.gumball.add(shaft, cone, hit)
      if (scaleBox) {
        const scale = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.06, 0.06), mat(color))
        scale.position.copy(dir.clone().multiplyScalar(0.6)); scale.userData.handle = `scale-${name}`
        this.gumball.add(scale)
      }
    }
    if (this.sub) {
      this.gumball.position.copy(this.sub.mid)
      if (this.sub.kind === 'wall') arrow(this.sub.normal.clone(), 0xff6a2b, 'wall', false)
      else arrow(new THREE.Vector3(0, 0, 1), 0x4f7dff, 'topz', false)
    } else {
      const box = new THREE.Box3()
      for (const m of sel) for (const [x, y] of m.footprint[0]) box.expandByPoint(new THREE.Vector3(x, y, m.base_m))
      const c = box.getCenter(new THREE.Vector3())
      this.gumball.position.set(c.x, c.y, box.min.z)
      arrow(this.cpX, 0xe04848, 'x')
      arrow(this.cpY, 0x38b35a, 'y')
      arrow(new THREE.Vector3(0, 0, 1), 0x4f7dff, 'z')
      const arc = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.009, 6, 28, Math.PI / 2), mat(0x4f7dff))
      arc.rotation.z = Math.PI / 8 + this.cpAngle
      const arcHit = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.06, 6, 24, Math.PI / 2), new THREE.MeshBasicMaterial({ visible: false }))
      arcHit.rotation.z = arc.rotation.z
      arcHit.userData.handle = 'rotate-z'
      this.gumball.add(arc, arcHit)
    }
    this.gumball.traverse((o) => { o.renderOrder = 20; onLayers(o, LAYER_ALL) })
    this.dirty = true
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

  private massMeshes() { return [...this.viewsById.values()].filter((k) => k.group.visible).map((k) => k.mesh) }

  private pickMass(v: View, x: number, y: number): string | null {
    const curve = this.pickCurve(v, x, y)
    if (curve) return curve
    if (v.kind !== 'perspective') return this.pickWire(v, x, y)
    const hit = this.ray(v, x, y).intersectObjects(this.massMeshes(), false)[0]
    const id = hit?.object.userData.id as string | undefined
    const m = this.masses.find((mm) => mm.id === id)
    return m && !m.locked ? m.id : null
  }

  /** Parallel views show wires, so a click picks the nearest edge on screen, as in Rhino. */
  private pickWire(v: View, x: number, y: number): string | null {
    let best: string | null = null, bd = 8
    for (const m of this.masses) {
      if (m.locked || this.hidden.has(m.id)) continue
      if (m.solid) {
        const pos = this.viewsById.get(m.id)?.edges.getAttribute('position')
        if (!pos) continue
        for (let i = 0; i < pos.count; i += 2) {
          const a = this.screenOf(v, new THREE.Vector3(pos.getX(i), pos.getY(i), pos.getZ(i)))
          const b = this.screenOf(v, new THREE.Vector3(pos.getX(i + 1), pos.getY(i + 1), pos.getZ(i + 1)))
          const d = distToSeg(x, y, a, b)
          if (d < bd) { bd = d; best = m.id }
        }
        continue
      }
      for (const r of m.footprint) {
        for (const z of v.kind === 'top' ? [m.base_m + m.height_m] : [m.base_m, m.base_m + m.height_m]) {
          for (let i = 0; i < r.length - 1; i++) {
            const a = this.screenOf(v, new THREE.Vector3(r[i][0], r[i][1], z))
            const b = this.screenOf(v, new THREE.Vector3(r[i + 1][0], r[i + 1][1], z))
            const d = distToSeg(x, y, a, b)
            if (d < bd) { bd = d; best = m.id }
          }
        }
      }
    }
    if (best) return best
    // Failing an edge, the mesh under the cursor (from inside a plan, for instance).
    const hit = this.ray(v, x, y).intersectObjects(this.massMeshes(), false)[0]
    const id = hit?.object.userData.id as string | undefined
    const m = this.masses.find((mm) => mm.id === id)
    return m && !m.locked ? m.id : null
  }

  /** One wall or the roof of a mass: the face under the cursor. */
  private pickFace(v: View, x: number, y: number): SubPick | null {
    const hit = this.ray(v, x, y).intersectObjects(this.massMeshes(), false)[0]
    if (!hit?.face) return null
    const id = hit.object.userData.id as string
    const m = this.masses.find((k) => k.id === id)
    if (!m || m.locked) return null
    const n = hit.face.normal
    if (Math.abs(n.z) > 0.9) {
      const c = this.ringCentre(m.footprint[0])
      c.z = m.base_m + m.height_m
      return { id, kind: 'top', mid: c, normal: new THREE.Vector3(0, 0, 1), a: c.clone(), b: c.clone() }
    }
    let best: SubPick | null = null, bd = Infinity
    m.footprint.forEach((r, ri) => {
      const ccw = planSign(r) > 0 === (ri === 0)
      for (let i = 0; i < r.length - 1; i++) {
        const [ax, ay] = r[i], [bx, by] = r[i + 1]
        const L = Math.hypot(bx - ax, by - ay)
        if (L < 1e-6) continue
        const s = ccw ? 1 : -1
        const nx = (s * (by - ay)) / L, ny = (-s * (bx - ax)) / L
        if (nx * n.x + ny * n.y < 0.9) continue
        const d = distToSeg(hit.point.x, hit.point.y, [ax, ay], [bx, by])
        if (d < bd) {
          bd = d
          best = { id, kind: 'wall', mid: new THREE.Vector3((ax + bx) / 2, (ay + by) / 2, m.base_m + m.height_m / 2),
            normal: new THREE.Vector3(nx, ny, 0), a: new THREE.Vector3(ax, ay, m.base_m), b: new THREE.Vector3(bx, by, m.base_m + m.height_m) }
        }
      }
    })
    return best
  }

  private showSub(s: SubPick) {
    this.sub = s
    this.selected.clear()
    this.drawSub()
    this.syncMasses()
    this.cb.onSelect([])
    this.pushState()
    this.cb.onPrompt({ text: s.kind === 'wall' ? `Wall of ${s.id}: drag the arrow, or click it to type a distance` : `Roof of ${s.id}: drag the arrow for storeys, or click it to type`, options: [], active: false })
  }

  private drawSub() {
    disposeTree(this.subGroup)
    this.subGroup.clear()
    const s = this.sub
    if (!s) return
    let g: THREE.BufferGeometry
    if (s.kind === 'wall') {
      const { a, b } = s
      g = new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute([
        a.x, a.y, a.z, b.x, b.y, a.z, b.x, b.y, b.z, a.x, a.y, a.z, b.x, b.y, b.z, a.x, a.y, b.z], 3))
    } else {
      const m = this.masses.find((k) => k.id === s.id)
      if (!m) return
      g = new THREE.ShapeGeometry(shapeOf(m.footprint))
      g.translate(0, 0, m.base_m + m.height_m + 0.02)
    }
    const mesh = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: this.col.face, side: THREE.DoubleSide, transparent: true, opacity: 0.45, depthTest: false }))
    mesh.renderOrder = 12
    onLayers(mesh, LAYER_ALL)
    this.subGroup.add(mesh)
    this.dirty = true
  }

  /** After pushing a wall or raising a roof, the picked face is where it now is, ready for more. */
  private followSub(e: Edit) {
    const s = this.sub
    if (!s) return
    if (e.kind === 'wall') {
      const d = s.normal.clone().multiplyScalar(Number((e.params as { distance: number }).distance))
      s.mid.add(d); s.a.add(d); s.b.add(d)
    } else if (e.kind === 'storeys') {
      s.mid.z += Number((e.params as { delta: number }).delta) * this.ftf
    }
    this.drawSub()
    this.buildGumball()
  }

  private clearSub() {
    if (!this.sub) return
    this.sub = null
    disposeTree(this.subGroup)
    this.subGroup.clear()
    this.buildGumball()
    this.pushState()
    if (!this.flow) this.cb.onPrompt({ text: 'Command', options: [], active: false })
  }

  // ---------------------------------------------------------------- snapping

  private snapData() {
    if (this.snapCache) return this.snapCache
    const points: SnapPoint[] = []
    const segs: Seg[] = []
    const addRing = (r: Ring, z: number, ends = true, mids = true) => {
      for (let i = 0; i < r.length - 1; i++) {
        const a = new THREE.Vector3(r[i][0], r[i][1], z), b = new THREE.Vector3(r[i + 1][0], r[i + 1][1], z)
        if (ends) points.push({ p: a, kind: 'End' })
        if (mids) points.push({ p: a.clone().add(b).multiplyScalar(0.5), kind: 'Mid' })
        segs.push({ a, b })
      }
    }
    for (const r of this.sceneData?.site ?? []) { addRing(r, 0); points.push({ p: this.ringCentre(r), kind: 'Cen' }) }
    for (const m of this.masses) {
      if (this.hidden.has(m.id) || (this.drag?.mode === 'move-free' && this.selected.has(m.id))) continue
      if (m.solid) {
        const pos = this.viewsById.get(m.id)?.edges.getAttribute('position')
        if (pos) for (let i = 0; i < pos.count; i += 2) {
          const a = new THREE.Vector3(pos.getX(i), pos.getY(i), pos.getZ(i)), b = new THREE.Vector3(pos.getX(i + 1), pos.getY(i + 1), pos.getZ(i + 1))
          segs.push({ a, b })
          points.push({ p: a, kind: 'End' }, { p: b, kind: 'End' }, { p: a.clone().add(b).multiplyScalar(0.5), kind: 'Mid' })
        }
        if (m.solid.vertices.length <= 4000) for (const [x, y, z] of m.solid.vertices) points.push({ p: new THREE.Vector3(x, y, z), kind: 'Vertex' })
        continue
      }
      for (const z of [m.base_m, m.base_m + m.height_m]) {
        for (const r of m.footprint) addRing(r, z)
        const c = this.ringCentre(m.footprint[0])
        c.z = z
        points.push({ p: c, kind: 'Cen' })
      }
    }
    // Curves: ends and vertices, middles of segments, and a circle's centre and quadrants.
    for (const c of this.curves) {
      if (this.hidden.has(c.id) || (this.drag?.mode === 'move-free' && this.selected.has(c.id))) continue
      const pts = c.points.map((q) => new THREE.Vector3(q[0], q[1], q[2]))
      const n = c.closed ? pts.length : pts.length - 1
      for (let i = 0; i < n; i++) {
        const a = pts[i], b = pts[(i + 1) % pts.length]
        segs.push({ a, b })
        if (!c.circle) points.push({ p: a.clone().add(b).multiplyScalar(0.5), kind: 'Mid' })
      }
      if (c.circle) {
        const [cx, cy, cz, r] = c.circle
        const o = new THREE.Vector3(cx, cy, cz)
        points.push({ p: o, kind: 'Cen' })
        for (const d of [this.cpX, this.cpY]) for (const k of [1, -1]) points.push({ p: o.clone().add(d.clone().multiplyScalar(k * r)), kind: 'Quad' })
      } else {
        for (const q of c.closed ? pts : [pts[0], pts.at(-1)!, ...pts.slice(1, -1)]) points.push({ p: q, kind: 'End' })
      }
    }
    // Corners of the buildings around, at the ground, so a mass can line up with a neighbour.
    const site = this.siteRing.length ? this.ringCentre(this.siteRing) : new THREE.Vector3()
    for (const b of this.sceneData?.context ?? []) {
      if (site.distanceTo(new THREE.Vector3(b.footprint[0][0][0], b.footprint[0][0][1], 0)) > 120) continue
      addRing(b.footprint[0], 0, true, false)
    }
    // Intersections in plan, level by level. Skipped for very busy scenes.
    if (segs.length < 500) {
      for (let i = 0; i < segs.length; i++) {
        for (let j = i + 1; j < segs.length; j++) {
          if (Math.abs(segs[i].a.z - segs[j].a.z) > 1e-3) continue
          const p = segCross(segs[i], segs[j])
          if (p) points.push({ p, kind: 'Int' })
        }
      }
    }
    this.snapCache = { points, segs }
    return this.snapCache
  }

  private objectSnap(v: View, x: number, y: number, from?: THREE.Vector3): { p: THREE.Vector3; label: string } | null {
    const { points, segs } = this.snapData()
    let best: THREE.Vector3 | null = null, label = '', bd = SNAP_PX
    for (const s of points) {
      if (!this.snaps.has(s.kind)) continue
      const q = this.screenOf(v, s.p)
      const d = Math.hypot(q[0] - x, q[1] - y)
      if (d < bd - (s.kind === 'End' ? 2 : 0)) { bd = d; best = s.p; label = s.kind }
    }
    if (best) return { p: best.clone(), label }
    if (this.snaps.has('Perp') && from) {
      for (const s of segs) {
        const d = s.b.clone().sub(s.a)
        const L2 = d.lengthSq()
        if (L2 < 1e-6) continue
        const t = from.clone().sub(s.a).dot(d) / L2
        if (t < 0 || t > 1) continue
        const p = s.a.clone().add(d.multiplyScalar(t))
        const q = this.screenOf(v, p)
        const e = Math.hypot(q[0] - x, q[1] - y)
        if (e < bd) { bd = e; best = p; label = 'Perp' }
      }
    }
    if (best) return { p: best.clone(), label }
    if (this.snaps.has('Near')) {
      for (const s of segs) {
        const a = this.screenOf(v, s.a), b = this.screenOf(v, s.b)
        const dx = b[0] - a[0], dy = b[1] - a[1], L2 = dx * dx + dy * dy
        if (L2 < 1) continue
        const t = Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / L2))
        const e = Math.hypot(a[0] + t * dx - x, a[1] + t * dy - y)
        if (e < bd) { bd = e; best = s.a.clone().lerp(s.b, t); label = 'Near' }
      }
    }
    return best ? { p: best.clone(), label } : null
  }

  /** The point the cursor means: object snap first, then the view's construction plane with Ortho,
   * grid and any typed distance or angle. After the first point, with Planar on, the plane passes
   * through the last point; a command can also fix the height of a flat plane (elev). */
  private pointAt(v: View, x: number, y: number, a: Ask | null): { p: THREE.Vector3; label: string } | null {
    const from = a?.from
    const cp = this.cpOf(v)
    const n = Engine.normal(cp)
    const r = this.ray(v, x, y)
    let anchor = cp.o.clone()
    if (Engine.flat(cp) && (a?.elev !== undefined || (from && this.planar))) anchor.z = a?.elev ?? from!.z
    else if (from && this.planar) anchor = from.clone()
    const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(n, anchor)
    let p = r.ray.intersectPlane(plane, new THREE.Vector3())
    // Looking along the plane (an upright plane seen from the top), use the plane through the view's
    // own target facing the camera instead, so a point can still be picked.
    if (!p || p.distanceTo(v.camera.position) > 3000) {
      const facing = new THREE.Plane().setFromNormalAndCoplanarPoint(v.camera.getWorldDirection(new THREE.Vector3()), from ?? anchor)
      p = r.ray.intersectPlane(facing, new THREE.Vector3())
      if (!p || p.distanceTo(v.camera.position) > 3000) return null
    }
    if (this.osnap && !a?.bare && a) {
      const s = this.objectSnap(v, x, y, from)
      if (s) return this.applyLock(s.p, from, s.label)
    }
    let label = ''
    if (!a?.bare) {
      const local = (q: THREE.Vector3) => { const d = q.clone().sub(cp.o); return new THREE.Vector3(d.dot(cp.x), d.dot(cp.y), d.dot(n)) }
      const q = local(p)
      if (from && (this.ortho !== this.shift)) {
        const f = local(from)
        if (Math.abs(q.x - f.x) > Math.abs(q.y - f.y)) q.y = f.y
        else q.x = f.x
      }
      if (this.gridSnap) {
        const g = this.snapSize
        q.x = Math.round(q.x / g) * g
        q.y = Math.round(q.y / g) * g
        label = 'grid'
      }
      p = cp.o.clone().add(cp.x.clone().multiplyScalar(q.x)).add(cp.y.clone().multiplyScalar(q.y)).add(n.clone().multiplyScalar(q.z))
    }
    return this.applyLock(p, from, label)
  }

  private applyLock(p: THREE.Vector3, from: THREE.Vector3 | undefined, label: string) {
    if (from && (this.lock.dist !== undefined || this.lock.angle !== undefined)) {
      const d = p.clone().sub(from)
      let ang = Math.atan2(d.y, d.x)
      if (this.lock.angle !== undefined) ang = this.cpAngle + (this.lock.angle * Math.PI) / 180
      const len = this.lock.dist ?? Math.hypot(d.x, d.y)
      p = from.clone().add(new THREE.Vector3(Math.cos(ang) * len, Math.sin(ang) * len, 0))
      label = 'locked'
    }
    return { p, label }
  }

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

  private showSnap(v: View | null, hit: { p: THREE.Vector3; label: string } | null) {
    const named = !!hit && hit.label !== '' && hit.label !== 'grid'
    this.snapMarker.visible = !!hit
    if (hit) {
      this.snapMarker.position.copy(hit.p)
      ;(this.snapMarker.material as THREE.MeshBasicMaterial).color.setHex(named ? this.col.draft : this.col.wire)
    }
    if (named && v && hit) {
      const [sx, sy] = this.screenOf(v, hit.p)
      this.snapEl.style.display = 'block'
      this.snapEl.style.left = `${sx + 10}px`
      this.snapEl.style.top = `${sy + 8}px`
      this.snapEl.textContent = hit.label === 'locked' ? 'Locked' : hit.label
    } else this.snapEl.style.display = 'none'
    this.dirty = true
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
    if (this.active !== v) { this.active = v; this.layout(); this.pushState() }
    this.shift = e.shiftKey
    this.lastXY = [x, y]
    this.renderer.domElement.setPointerCapture(e.pointerId)
    if (e.button === 2 || e.button === 1) {
      const zoom = e.ctrlKey || e.metaKey
      const mode = zoom && e.shiftKey ? 'orbit' : zoom ? 'zoom' : e.button === 1 || e.shiftKey || v.kind !== 'perspective' ? 'pan' : 'orbit'
      this.saveView()
      this.drag = { mode, v, x, y, x0: x, y0: y, right: e.button === 2 }
      return
    }
    const a = this.ask
    if (a?.want === 'face') {
      const f = this.planeAt(v, x, y)
      if (f) this.answer({ t: 'face', ...f })
      else this.cb.onLog('Click a face of a mass, or a flat closed curve')
      return
    }
    if (a && a.want !== 'pick' && a.want !== 'enter') {
      if (a.want === 'height') {
        const h = this.heightAt(v, x, y, a.base!)
        if (h === null) { this.cb.onLog('Pick a height in Perspective, Front or Right, or type it'); return }
        this.answer({ t: 'number', v: h })
        return
      }
      const hit = this.pointAt(v, x, y, a)
      if (hit) this.answer({ t: 'point', p: hit.p })
      return
    }
    if (a?.want === 'enter') return
    const handle = this.pickHandle(v, x, y)
    if (handle) {
      this.drag = { mode: handle, v, x, y, x0: x, y0: y, start: clone(this.masses), origin: this.gumball.position.clone(), alt: e.altKey }
      return
    }
    if ((e.ctrlKey || e.metaKey) && e.shiftKey) {
      const s = this.pickFace(v, x, y)
      if (s) { this.showSub(s); return }
    }
    const plain = !e.shiftKey && !e.ctrlKey && !e.metaKey
    this.drag = { mode: 'select', v, x, y, x0: x, y0: y, shift: e.shiftKey, ctrl: e.ctrlKey || e.metaKey, over: plain && !a ? this.pickMass(v, x, y) : null, alt: e.altKey }
  }

  private onMove = (e: PointerEvent) => {
    const { x, y } = this.local(e)
    const v = this.viewAt(x, y)
    this.shift = e.shiftKey
    const d = this.drag
    this.renderer.domElement.style.cursor = this.ask && this.ask.want !== 'pick' && this.ask.want !== 'enter' ? 'crosshair' : 'default'
    if (v) {
      const a = this.ask
      if (a?.want === 'height') {
        const h = this.heightAt(v, x, y, a.base!)
        if (h !== null) a.hover?.(a.base!, h)
      } else if (!d) {
        const hit = this.pointAt(v, x, y, a)
        if (hit) this.cb.onCursor(((c) => [c.x, c.y, c.z] as [number, number, number])(this.toCP(hit.p)))
        if (a && a.want === 'point') {
          this.showSnap(v, a.bare ? null : hit)
          a.hover?.(hit?.p ?? null)
        } else if (!a) {
          this.setHover(this.pickMass(v, x, y))
        }
      }
    }
    if (!d) return
    const dv = d.v as View
    const dx = x - (d.x as number), dy = y - (d.y as number)
    if (d.mode === 'orbit') this.orbit(dv, dx, dy)
    else if (d.mode === 'pan') this.pan(dv, dx, dy)
    else if (d.mode === 'zoom') this.zoom(dv, Math.exp(dy * 0.01), null)
    else if (d.mode === 'select') {
      // Dragging an object moves it, as in Rhino. Only a drag from empty space is a window.
      if (d.over && Math.hypot(x - (d.x0 as number), y - (d.y0 as number)) >= 4) { this.startObjectDrag(d, dv, x, y); return }
      if (!d.over) this.showWindow(d.x as number, d.y as number, x, y)
      return
    }
    else if (d.mode === 'move-free') { this.objectDrag(dv, x, y); return }
    else { this.gumballDrag(dv, x, y); return }
    d.x = x; d.y = y
  }

  private onLeave = () => {
    this.setHover(null)
    this.cb.onCursor(null)
    this.snapEl.style.display = 'none'
    if (this.ask?.want !== 'point') this.snapMarker.visible = false
  }

  private onUp = (e: PointerEvent) => {
    const { x, y } = this.local(e)
    const d = this.drag
    this.drag = null
    if (!d) return
    if (d.right && Math.hypot(x - (d.x0 as number), y - (d.y0 as number)) < 4) { this.enterKey(); return }
    if (d.mode === 'select') {
      this.boxEl.style.display = 'none'
      const v = d.v as View
      if (d.over || (Math.abs(x - (d.x as number)) < 4 && Math.abs(y - (d.y as number)) < 4)) {
        const id = this.pickMass(v, x, y)
        const s = new Set(d.shift || d.ctrl ? this.selected : [])
        if (id) { if (d.ctrl) s.delete(id); else s.add(id) }
        this.select([...s])
        if (this.ask?.want === 'pick') this.publishPrompt()
      } else this.windowSelect(v, d.x as number, d.y as number, x, y, !!d.shift, !!d.ctrl)
    } else if (String(d.mode).match(/^(move|scale|rotate)/)) {
      this.cb.onLive(null)
      const held = this.heldMasses
      this.heldMasses = null
      if (held && !d.moved) this.setMasses(held)
      if (d.mode === 'move-free') {
        this.snapCache = null
        this.snapMarker.visible = false
        this.snapEl.style.display = 'none'
      }
      if (d.edit && d.moved) {
        this.cb.onLog(String(d.note ?? ''))
        this.emitDone(d.edit as Edit)
      } else if (d.mode === 'move-free') {
        if (!held) this.setMasses(d.start as VMass[])
        if (d.startCurves) { this.curves = d.startCurves as VCurve[]; this.syncCurves() }
        this.cb.onPrompt({ text: 'Command', options: [], active: false })
      } else if (!d.moved) {
        this.startFlow(() => this.flowHandleValue(String(d.mode)), '')
      }
    }
  }

  private onWheel = (e: WheelEvent) => {
    e.preventDefault()
    const { x, y } = this.local(e)
    const v = this.viewAt(x, y)
    if (!v) return
    if (Date.now() - this.lastWheelPose > 600) this.saveView()
    this.lastWheelPose = Date.now()
    const line = e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : 1
    const dx = e.deltaX * line, dy = e.deltaY * line
    // The wheel always zooms, however the system reports it: a Mac sends fractional steps for a
    // mouse as well as a trackpad, so the two cannot be told apart reliably. Option+scroll rotates
    // and Shift+scroll pans, for a trackpad with no right button to drag.
    if (e.altKey) { this.orbit(v, -dx * 0.8, -dy * 0.8); return }
    if (e.shiftKey) { this.pan(v, -dx, -dy); return }
    // A pinch arrives as a small wheel step with Ctrl held, so it needs a stronger factor.
    const f = e.ctrlKey ? Math.max(-25, Math.min(25, dy)) * 0.01 : dy * 0.0015
    this.zoom(v, Math.exp(f), { x, y })
  }

  private onDbl = (e: MouseEvent) => {
    const { x, y } = this.local(e)
    const v = this.viewAt(x, y)
    if (v && y - v.rect.y < 26 && x - v.rect.x < 120) this.toggleMax(v.kind)
  }

  private orbit(v: View, dx: number, dy: number) {
    if (v.kind !== 'perspective') { this.pan(v, dx, dy); return }
    v.camera.updateMatrixWorld()
    const right = new THREE.Vector3().setFromMatrixColumn(v.camera.matrixWorld, 0)
    const up = new THREE.Vector3().setFromMatrixColumn(v.camera.matrixWorld, 1)
    const turn = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), -dx * ROTATE_PER_PX)
    const tilt = new THREE.Quaternion().setFromAxisAngle(right, -dy * ROTATE_PER_PX)
    const q = turn.multiply(tilt)
    // The up direction turns with the view, so it can pass over the top without a jump or a stop.
    v.camera.position.sub(v.target).applyQuaternion(q).add(v.target)
    v.camera.up.copy(up.applyQuaternion(q))
    v.camera.lookAt(v.target)
    this.dirty = true
  }

  private pan(v: View, dx: number, dy: number) {
    const s = this.pxSize(v, v.target)
    v.camera.updateMatrixWorld()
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

  // ---------------------------------------------------------------- view history

  private poses(): ViewPose[] {
    return this.views.map((v) => ({
      position: v.camera.position.clone(), up: v.camera.up.clone(), target: v.target.clone(),
      zoom: v.camera instanceof THREE.OrthographicCamera ? v.camera.zoom : 1,
    }))
  }

  private putPoses(ps: ViewPose[]) {
    this.views.forEach((v, i) => {
      v.camera.position.copy(ps[i].position)
      v.camera.up.copy(ps[i].up)
      v.target.copy(ps[i].target)
      if (v.camera instanceof THREE.OrthographicCamera) { v.camera.zoom = ps[i].zoom; v.camera.updateProjectionMatrix() }
      v.camera.lookAt(v.target)
      v.camera.updateMatrixWorld()
    })
    this.dirty = true
  }

  private saveView() {
    this.viewPast.push(this.poses())
    if (this.viewPast.length > 50) this.viewPast.shift()
    this.viewFuture = []
  }

  private stepView(back: boolean) {
    const from = back ? this.viewPast : this.viewFuture, to = back ? this.viewFuture : this.viewPast
    const ps = from.pop()
    if (!ps) return
    to.push(this.poses())
    this.putPoses(ps)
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
      const pts = m.solid ? m.solid.vertices.map(([px, py, pz]) => new THREE.Vector3(px, py, pz))
        : m.footprint[0].flatMap(([px, py]) => [new THREE.Vector3(px, py, m.base_m), new THREE.Vector3(px, py, m.base_m + m.height_m)])
      const scr = pts.map((p) => this.screenOf(v, p))
      const inside = scr.map(([sx, sy]) => sx >= ax && sx <= bx && sy >= ay && sy <= by)
      const minx = Math.min(...scr.map((p) => p[0])), maxx = Math.max(...scr.map((p) => p[0]))
      const miny = Math.min(...scr.map((p) => p[1])), maxy = Math.max(...scr.map((p) => p[1]))
      const touches = !(maxx < ax || minx > bx || maxy < ay || miny > by)
      const hit = crossing ? touches : inside.every(Boolean)
      if (hit) { if (remove) s.delete(m.id); else s.add(m.id) }
    }
    for (const c of this.curves) {
      if (this.hidden.has(c.id)) continue
      const scr = c.points.map((q) => this.screenOf(v, new THREE.Vector3(q[0], q[1], q[2])))
      const inBox = ([sx, sy]: [number, number]) => sx >= ax && sx <= bx && sy >= ay && sy <= by
      const n = c.closed ? scr.length : scr.length - 1
      const crosses = () => scr.some(inBox) || Array.from({ length: n }, (_, i) => segHitsBox(scr[i], scr[(i + 1) % scr.length], ax, ay, bx, by)).some(Boolean)
      const hit = crossing ? crosses() : scr.every(inBox)
      if (hit) { if (remove) s.delete(c.id); else s.add(c.id) }
    }
    this.select([...s])
    if (this.ask?.want === 'pick') this.publishPrompt()
  }

  // ---------------------------------------------------------------- gumball drag

  private ids() { return [...this.selected] }

  private gumballDrag(v: View, x: number, y: number) {
    const d = this.drag!
    const origin = d.origin as THREE.Vector3
    const start = d.start as VMass[]
    const mode = String(d.mode)
    if (Math.hypot(x - (d.x0 as number), y - (d.y0 as number)) < 3 && !d.moved) return
    const name = mode.split('-')[1]
    const r0 = this.ray(v, d.x as number, d.y as number), r1 = this.ray(v, x, y)
    let edit: Edit | null = null
    if (mode.startsWith('rotate')) {
      const plane = new THREE.Plane(new THREE.Vector3(0, 0, 1), -origin.z)
      const a = r0.ray.intersectPlane(plane, new THREE.Vector3()), b = r1.ray.intersectPlane(plane, new THREE.Vector3())
      if (!a || !b) return
      let ang = (Math.atan2(b.y - origin.y, b.x - origin.x) - Math.atan2(a.y - origin.y, a.x - origin.x)) * 180 / Math.PI
      ang = Math.round(ang / 5) * 5
      edit = this.makeEdit('rotate', this.ids(), { angle: ang, ox: origin.x, oy: origin.y })
      d.note = `Rotate ${ang} degrees`
    } else {
      if ((name === 'wall' || name === 'topz') && !this.sub) return
      const axis = name === 'x' ? this.cpX : name === 'y' ? this.cpY : name === 'wall' ? this.sub!.normal.clone() : new THREE.Vector3(0, 0, 1)
      const camDir = v.camera.getWorldDirection(new THREE.Vector3())
      const n = axis.clone().cross(camDir).cross(axis).normalize()
      if (n.lengthSq() < 1e-6) return
      const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(n, origin)
      const a = r0.ray.intersectPlane(plane, new THREE.Vector3()), b = r1.ray.intersectPlane(plane, new THREE.Vector3())
      if (!a || !b) return
      let t = b.sub(a).dot(axis)
      const snapT = (q: number) => (this.gridSnap ? Math.round(q / this.snapSize) * this.snapSize : q)
      if (mode === 'move-wall') {
        t = snapT(t)
        const s = this.sub!
        edit = this.makeEdit('wall', [s.id], { mx: s.mid.x, my: s.mid.y, nx: s.normal.x, ny: s.normal.y, distance: t })
        d.note = `Push wall ${t.toFixed(1)} m`
      } else if (mode === 'move-topz') {
        const dk = Math.round(t / this.ftf)
        edit = this.makeEdit('storeys', [this.sub!.id], { delta: dk })
        d.note = `Storeys ${dk >= 0 ? '+' : ''}${dk}`
      } else if (mode.startsWith('move')) {
        const ids = this.ids()
        if (name === 'z') {
          const dk = Math.round(t / this.ftf)
          edit = d.alt
            ? this.makeEdit('copy', ids, { dx: 0, dy: 0, dstoreys: dk, new_ids: (d.newIds as string[]) ?? (d.newIds = ids.map(() => this.freshId())) })
            : this.makeEdit('move', ids, { dx: 0, dy: 0, dstoreys: dk })
          d.note = `Lift ${dk} storeys`
        } else {
          t = snapT(t)
          const dv = axis.multiplyScalar(t)
          edit = d.alt
            ? this.makeEdit('copy', ids, { dx: dv.x, dy: dv.y, dstoreys: 0, new_ids: (d.newIds as string[]) ?? (d.newIds = ids.map(() => this.freshId())) })
            : this.makeEdit('move', ids, { dx: dv.x, dy: dv.y, dstoreys: 0 })
          d.note = `${d.alt ? 'Copy' : 'Move'} ${name.toUpperCase()} ${t.toFixed(1)} m`
        }
      } else if (name === 'z') {
        const dk = Math.round(t / this.ftf)
        edit = this.makeEdit('storeys', this.ids(), { delta: dk })
        d.note = `Storeys ${dk >= 0 ? '+' : ''}${dk}`
      } else {
        const ext = this.halfExtent(start, axis, origin)
        const f = Math.max(0.1, (ext + snapT(t)) / ext)
        edit = this.makeEdit('scale', this.ids(), { fu: name === 'x' ? f : 1, fv: name === 'y' ? f : 1, ox: origin.x, oy: origin.y, angle: (this.cpAngle * 180) / Math.PI })
        d.note = `Scale ${name.toUpperCase()} x${f.toFixed(2)}`
      }
    }
    if (!edit) return
    const next = applyLocal(start, edit, this.ftf)
    if (!next) return
    d.moved = true
    d.edit = edit
    this.masses = next
    this.syncMasses()
    this.gumball.position.copy(origin)
    this.cb.onLive(next)
    this.cb.onPrompt({ text: String(d.note), options: [], active: true })
  }

  private halfExtent(ms: VMass[], axis: THREE.Vector3, origin: THREE.Vector3) {
    let e = 1
    for (const m of ms) {
      if (!this.selected.has(m.id)) continue
      for (const [x, y] of m.footprint[0]) e = Math.max(e, Math.abs((x - origin.x) * axis.x + (y - origin.y) * axis.y))
    }
    return e
  }

  /** A plain drag on an object: it is selected, then follows the cursor on the plane of the view,
   * landing on object snaps and the grid. Alt copies, as with the gumball. */
  private startObjectDrag(d: { [k: string]: unknown }, v: View, x: number, y: number) {
    const id = d.over as string
    if (!this.selected.has(id)) this.select([id])
    const m = this.masses.find((k) => k.id === id)
    const c = this.curves.find((k) => k.id === id)
    if (!m && !c) { this.drag = null; return }
    const grab = m ? this.ray(v, d.x0 as number, d.y0 as number).intersectObjects(this.massMeshes(), false).find((h) => h.object.userData.id === id)?.point : null
    const elev = c ? c.points[0][2] : grab?.z ?? m!.base_m + m!.height_m
    const ask: Ask = { prompt: '', want: 'point', elev }
    // The object leaves its own snap points behind, or a corner would chase the cursor.
    Object.assign(d, { mode: 'move-free', start: clone(this.masses), startCurves: clone(this.curves) })
    this.snapCache = null
    const from = this.pointAt(v, d.x0 as number, d.y0 as number, ask)?.p
    if (!from) { this.drag = null; return }
    Object.assign(d, { origin: from, ask: { ...ask, from } })
    this.gumball.visible = false
    this.objectDrag(v, x, y)
  }

  private objectDrag(v: View, x: number, y: number) {
    const d = this.drag!
    const start = d.start as VMass[], startCurves = d.startCurves as VCurve[], from = d.origin as THREE.Vector3
    const hit = this.pointAt(v, x, y, d.ask as Ask)
    if (!hit) return
    this.showSnap(v, hit)
    const ids = this.ids()
    const dx = hit.p.x - from.x, dy = hit.p.y - from.y
    const dk = v.kind === 'top' || v.kind === 'perspective' ? 0 : Math.round((hit.p.z - from.z) / this.ftf)
    if (!dx && !dy && !dk) { d.moved = false; this.masses = start; this.curves = startCurves; this.syncMasses(); this.syncCurves(); return }
    const params = { dx, dy, dstoreys: dk }
    const edit = d.alt
      ? this.makeEdit('copy', ids, { ...params, new_ids: (d.newIds as string[]) ?? (d.newIds = ids.map(() => this.freshId())) })
      : this.makeEdit('move', ids, params)
    const both = applyLocalModel(start, startCurves, edit, this.ftf)
    if (!both) return
    const next = both.masses
    d.moved = true
    d.edit = edit
    d.note = `${d.alt ? 'Copy' : 'Move'} ${Math.hypot(dx, dy).toFixed(1)} m${dk ? `, ${dk} storeys` : ''}`
    this.masses = next
    this.curves = both.curves
    this.syncMasses()
    this.syncCurves()
    this.gumball.visible = false
    this.cb.onLive(next)
    this.cb.onPrompt({ text: String(d.note), options: [], active: true })
  }

  private makeEdit(kind: Edit['kind'], targets: string[], params: Record<string, unknown>): Edit {
    return { id: newEditId(), kind, targets, params, note: '', enabled: true }
  }

  private freshId() { return `h${this.nextId++}` }

  /** Show an edit here if it can be worked out here, and hand it on to keep. */
  private emit(edit: Edit) {
    this.emitCount++
    if (this.replaying) return // made before the in-command Undo; not made again
    const next = applyLocalModel(this.masses, this.curves, edit, this.ftf)
    if (next) { this.masses = next.masses; this.curves = next.curves; this.syncMasses(); this.syncCurves() }
    this.cb.onLive(null)
    this.emitDone(edit)
  }

  private emitDone(edit: Edit) {
    const made = (edit.params as { new_ids?: string[]; mass_id?: string; curve_id?: string })
    this.lastMade = made.new_ids ?? (made.mass_id ? [made.mass_id] : made.curve_id ? [made.curve_id] : [])
    // A picked face moves with its wall only once the server has accepted the push: a refused
    // push leaves it where it was (review round 10). Its arrow waits for the answer.
    const face = this.sub
    if (face && (edit.kind === 'wall' || edit.kind === 'storeys')) {
      this.subWaiting = true
      this.gumball.visible = false
      this.cb.onEdit(edit, (ok) => {
        this.subWaiting = false
        if (ok && this.sub === face) this.followSub(edit)
        else this.buildGumball()
      })
    } else this.cb.onEdit(edit)
    if (!this.flow) this.cb.onPrompt({ text: 'Command', options: [], active: false })
  }

  // ---------------------------------------------------------------- commands

  private startFlow(make: () => Flow, name: string) {
    this.cancel(true)
    if (name) this.lastCommand = name
    this.flowMake = make
    this.flowAnswers = []
    this.flowEmits = []
    this.flow = make()
    this.lock = {}
    this.gumball.visible = false
    this.setHover(null)
    this.advance(undefined)
  }

  private advance(a: Answer | undefined) {
    if (!this.flow) return
    this.lock = {}
    this.optPending = null
    const before = this.emitCount
    const r = a === undefined ? this.flow.next() : this.flow.next(a)
    if (a !== undefined) { this.flowAnswers.push(a); this.flowEmits.push(this.emitCount - before) }
    if (r.done) { this.endFlow(); return }
    this.ask = r.value as Ask
    if (this.replaying) return
    this.publishPrompt()
    if (this.ask.hover && this.ask.want === 'enter') this.ask.hover(null)
  }

  /** Is a command running? Undo then belongs to the command, not to the model. */
  get inCommand() { return !!this.flow }

  /** Undo inside a command, as in Rhino: remove the last input only (the last polyline point, the
   * last copy placed). The model is never stepped back past the start of the command. */
  undoInCommand(): boolean {
    if (!this.flow || !this.flowMake) return false
    if (!this.flowAnswers.length) { this.cb.onLog('Nothing to undo in this command'); return true }
    const answers = this.flowAnswers.slice(0, -1)
    const madeChanges = this.flowEmits.at(-1) ?? 0
    for (let i = 0; i < madeChanges; i++) this.cb.onUndo()
    this.flow.return()
    this.clearDraft()
    this.clearGhost()
    this.flow = this.flowMake()
    this.flowAnswers = []
    this.flowEmits = []
    this.replaying = true
    try {
      this.advance(undefined)
      for (const a of answers) { if (!this.flow) break; this.advance(a) }
    } finally { this.replaying = false }
    if (!this.flow) return true
    this.publishPrompt()
    this.ask?.hover?.(null)
    this.cb.onLog(madeChanges ? 'Undid the last step of this command' : 'Removed the last input')
    return true
  }

  private answer(a: Answer) { this.advance(a) }

  private endFlow() {
    this.flow = null
    this.flowMake = null
    this.flowAnswers = []
    this.flowEmits = []
    this.ask = null
    this.optPending = null
    this.clearDraft()
    this.clearGhost()
    this.snapMarker.visible = false
    this.snapEl.style.display = 'none'
    this.cb.onLive(null)
    this.buildGumball()
    this.cb.onPrompt({ text: 'Command', options: [], active: false })
    this.dirty = true
  }

  /** Esc: leave the command in progress. */
  cancel(quiet = false) {
    const had = !!this.flow
    if (this.flow) { this.flow.return(); this.endFlow() }
    if (had && !quiet) this.cb.onLog('Command cancelled')
    return had
  }

  private publishPrompt() {
    const a = this.ask
    if (!a) return
    if (this.optPending) {
      const cur = a.options?.find((o) => o.name === this.optPending)?.value
      this.cb.onPrompt({ text: `${this.optPending} <${cur}>`, options: [], active: true })
      return
    }
    const sel = a.want === 'pick' ? ` (${this.selected.size} selected)` : ''
    const lockNote = [this.lock.dist !== undefined ? `distance ${this.lock.dist}` : '', this.lock.angle !== undefined ? `angle ${this.lock.angle}` : ''].filter(Boolean).join(', ')
    // Rhino offers Undo in the prompt once there is an input to take back.
    const undo = this.flowAnswers.length && !a.options?.some((o) => o.name === 'Undo') ? [{ name: 'Undo', value: '' }] : []
    const options = withKeys([...(a.options ?? []), ...undo], a.optionKinds)
    this.promptOptions = options
    this.cb.onPrompt({ text: `${a.prompt}${sel}${lockNote ? ` [${lockNote}]` : ''}`, options, active: true })
  }

  /** The option named here: a number asks for its value; a choice moves on to the next one. */
  chooseOption(name: string) {
    const a = this.ask
    if (!a) return
    if (name === 'Undo' && !a.options?.some((o) => o.name === 'Undo')) { this.undoInCommand(); return }
    const kind = a.optionKinds?.[name]
    if (kind === 'number') { this.optPending = name; this.publishPrompt(); return }
    if (Array.isArray(kind)) {
      const cur = a.options?.find((o) => o.name === name)?.value ?? kind[0]
      this.answer({ t: 'option', name, value: kind[(kind.indexOf(cur) + 1) % kind.length] })
    }
  }

  private enterKey() {
    if (this.optPending) { this.optPending = null; this.publishPrompt(); return }
    if (this.flow) {
      if (this.ask?.allowEnter) this.answer({ t: 'enter' })
      else this.cancel()
      return
    }
    if (this.sub) { this.clearSub(); return }
    if (this.lastCommand) { this.cb.onLog(`Repeat: ${this.lastCommand}`); this.run(this.lastCommand) }
  }

  private onKeyUp = (e: KeyboardEvent) => { this.shift = e.shiftKey }

  private onKey = (e: KeyboardEvent) => {
    const t = e.target as HTMLElement
    this.shift = e.shiftKey
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT') && !t.classList.contains('vp-cmd')) return
    const inCmd = t?.classList.contains('vp-cmd')
    const mod = e.ctrlKey || e.metaKey
    if (mod && e.key.toLowerCase() === 'z') {
      e.preventDefault()
      if (e.shiftKey) { if (!this.flow) this.cb.onRedo() }
      else if (!this.undoInCommand()) this.cb.onUndo()
    }
    else if (mod && e.key.toLowerCase() === 'y') { e.preventDefault(); if (!this.flow) this.cb.onRedo() }
    else if (mod && e.key.toLowerCase() === 'a' && !inCmd) { e.preventDefault(); this.run('SelAll') }
    else if (this.navKey(e, !!inCmd)) e.preventDefault()
    else if (e.key === 'F8') { e.preventDefault(); this.run('Ortho') }
    else if (e.key === 'F9') { e.preventDefault(); this.run('Grid') }
    else if (e.key === 'F3') { e.preventDefault(); this.run('Osnap') }
    else if (e.key === 'Escape') { if (!this.cancel()) { this.clearSub(); this.select([]) } }
    else if ((e.key === 'Delete' || e.key === 'Backspace') && !inCmd && this.selected.size) this.run('Delete')
  }

  /** Rhino's view keys. In the command line the arrows belong to its list and history. */
  private navKey(e: KeyboardEvent, inCmd: boolean): boolean {
    const v = this.active ?? this.views[1]
    if (e.key === 'Home') { this.stepView(true); return true }
    if (e.key === 'End') { this.stepView(false); return true }
    if (e.key === 'PageUp' || e.key === 'PageDown') {
      this.saveView()
      this.zoom(v, e.key === 'PageUp' ? 0.85 : 1 / 0.85, null)
      return true
    }
    const arrow = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]
    if (!arrow || inCmd) return false
    this.saveView()
    const pan = e.shiftKey || v.kind !== 'perspective'
    const step = pan ? ARROW_PAN_PX : ARROW_ROTATE_PX
    if (pan) this.pan(v, arrow[0] * step, arrow[1] * step)
    else this.orbit(v, arrow[0] * step, arrow[1] * step)
    return true
  }

  /** Text from the command line: a new command, or the answer to what is being asked. */
  run(input: string): boolean {
    const text = input.trim()
    if (!text) { this.enterKey(); return true }
    if (this.flow) { this.answerText(text); return true }
    this.cb.onLog(text)
    const [word, ...args] = text.split(/\s+/)
    const name = word.toLowerCase().replace(/^[!_\-.]+/, '')
    const cmd = this.command(name, args, text)
    if (cmd === null) { this.cb.onLog(`Unknown command: ${word}`); return false }
    return true
  }

  private command(name: string, args: string[], text: string): boolean | null {
    const sel = () => this.masses.filter((m) => this.selected.has(m.id))
    const remember = () => { this.lastCommand = text }
    const need = (what: string) => { if (this.selected.size) return true; this.cb.onLog(`Select objects to ${what} first`); return false }
    const all = () => [...this.masses.filter((m) => !m.locked).map((m) => m.id), ...this.curves.map((c) => c.id)].filter((id) => !this.hidden.has(id))
    switch (name) {
      case 'box': this.startFlow(() => this.flowBox(), 'Box'); return true
      case 'line': this.startFlow(() => this.flowLine(), 'Line'); return true
      case 'polyline': case 'pline': this.startFlow(() => this.flowPolyline(), 'Polyline'); return true
      case 'rectangle': case 'rect': this.startFlow(() => this.flowRectangle(), 'Rectangle'); return true
      case 'circle': this.startFlow(() => this.flowCircle(), 'Circle'); return true
      case 'extrudecrv': case 'extrude': this.startFlow(() => this.flowExtrudeCrv(), 'ExtrudeCrv'); return true
      case 'move': case 'm': this.startFlow(() => this.flowMove(false), 'Move'); return true
      case 'copy': case 'c': this.startFlow(() => this.flowMove(true), 'Copy'); return true
      case 'rotate': case 'ro': this.startFlow(() => this.flowRotate(), 'Rotate'); return true
      case 'scale': case 'scale2': this.startFlow(() => this.flowScale(false), 'Scale'); return true
      case 'scale1': this.startFlow(() => this.flowScale(true), 'Scale1'); return true
      case 'mirror': this.startFlow(() => this.flowMirror(), 'Mirror'); return true
      case 'pushwall': case 'pushpull': case 'extrudesrf': this.startFlow(() => this.flowPushWall(), 'PushWall'); return true
      case 'undoview': this.stepView(true); return true
      case 'redoview': this.stepView(false); return true
      case 'distance': case 'dist': this.startFlow(() => this.flowDistance(), 'Distance'); return true
      case 'delete': case 'del':
        if (!need('delete')) return true
        remember()
        this.emit(this.makeEdit('delete', this.ids(), {}))
        this.select([])
        return true
      case 'floors': case 'storeys': {
        const n = Math.round(Number(args[0]))
        if (n >= 1) {
          if (need('change')) { remember(); this.emit(this.makeEdit('storeys', this.ids(), { floors: n })) }
          return true
        }
        this.startFlow(() => this.flowStoreys(), 'Storeys')
        return true
      }
      case 'lift': {
        const n = Math.round(Number(args[0] ?? 1))
        if (need('lift')) { remember(); this.emit(this.makeEdit('move', this.ids(), { dx: 0, dy: 0, dstoreys: n })) }
        return true
      }
      case 'booleanunion': case 'union': this.startFlow(() => this.flowUnion(), 'BooleanUnion'); return true
      case 'booleandifference': case 'difference': case 'bd': this.startFlow(() => this.flowDifference('difference'), 'BooleanDifference'); return true
      case 'booleansplit': case 'split': this.startFlow(() => this.flowDifference('split'), 'BooleanSplit'); return true
      case 'twist': this.startFlow(() => this.flowTwist(), 'Twist'); return true
      case 'bend': this.startFlow(() => this.flowBend(), 'Bend'); return true
      case 'taper': this.startFlow(() => this.flowTaper(), 'Taper'); return true
      case 'shear': this.startFlow(() => this.flowShear(), 'Shear'); return true
      case 'array': this.startFlow(() => this.flowArray(), 'Array'); return true
      case 'lock':
        if (!need('lock')) return true
        this.cb.onLock(this.ids(), true)
        this.select([])
        return true
      case 'unlock': case 'unlockall': this.cb.onLock('all', false); return true
      case 'hide':
        for (const id of this.selected) this.hidden.add(id)
        this.snapCache = null
        this.select([])
        return true
      case 'show': this.hidden.clear(); this.snapCache = null; this.syncMasses(); this.syncCurves(); return true
      case 'selall': this.select(all()); return true
      case 'selnone': this.select([]); return true
      case 'sellast': this.select(this.lastMade); return true
      case 'selcrv': this.select(this.curves.filter((c) => !this.hidden.has(c.id)).map((c) => c.id)); return true
      case 'invert': this.select(all().filter((id) => !this.selected.has(id))); return true
      case 'undo': this.cb.onUndo(); return true
      case 'redo': this.cb.onRedo(); return true
      case 'ze': case 'zoom': case 'zoomextents': this.zoomExtents(); return true
      case 'zs': this.zoomSelected(); return true
      case '4view': this.setMax(null); return true
      case 'maxview': this.toggleMax(this.active?.kind ?? 'perspective'); return true
      case 'top': case 'front': case 'right': case 'perspective': this.setMax(name as ViewKind); return true
      case 'grid': case 'snap': this.gridSnap = !this.gridSnap; this.cb.onLog(`Grid snap ${this.gridSnap ? 'on' : 'off'}`); this.pushState(); return true
      case 'ortho': this.ortho = !this.ortho; this.cb.onLog(`Ortho ${this.ortho ? 'on' : 'off'}`); this.pushState(); return true
      case 'osnap': this.osnap = !this.osnap; this.cb.onLog(`Object snap ${this.osnap ? 'on' : 'off'}`); this.pushState(); return true
      case 'snapsize': case 'gridsize': {
        const v = Number(args[0])
        if (v > 0) { this.setSnapSize(v); this.cb.onLog(`Grid ${v} m`) } else this.cb.onLog('Usage: SnapSize 0.5')
        return true
      }
      case 'cplane': {
        if (!args.length) { this.startFlow(() => this.flowCPlane(), 'CPlane'); return true }
        // CPlane Lot or CPlane World, typed or from the status bar: every view's standard plane.
        const m = args[0].toLowerCase()
        this.setCPlane(m === 'world' ? 'world' : 'lot')
        this.cb.onLog(`Construction planes: ${this.cpMode === 'lot' ? 'lined up with the lot' : 'world'}`)
        return true
      }
      case 'planar': this.planar = !this.planar; this.cb.onLog(`Planar ${this.planar ? 'on' : 'off'}`); this.pushState(); return true
      case 'area': {
        const a = sel().reduce((s, m) => s + planArea(m), 0)
        const f = sel().reduce((s, m) => s + planArea(m) * m.floors, 0)
        this.cb.onLog(sel().length ? `Plan ${a.toFixed(1)} m2, floor area ${f.toFixed(1)} m2, ${sel().length} object(s)` : 'Select objects first')
        return true
      }
      case 'what':
        for (const m of sel()) this.cb.onLog(`${m.id}: ${m.floors} storeys, base ${m.base_m.toFixed(1)} m, height ${m.height_m.toFixed(1)} m, plan ${planArea(m).toFixed(1)} m2`)
        if (!sel().length) this.cb.onLog('Select objects first')
        return true
      case 'help': case 'commands':
        this.cb.onLog(this.commandNames().map(([n]) => n).join(', '))
        return true
      default: {
        const v = this.verbs.find((k) => k.name === name)
        if (!v) return null
        remember()
        if (args.length) {
          // Typed in full, as in "Notch NE 6 6 2": the values go in the verb's own order.
          if (!sel().length) { this.cb.onLog(`Select objects to ${v.name} first`); return true }
          const keys = Object.keys(v.params)
          const p: Record<string, number | string> = Object.fromEntries(keys.map((k) => [k, v.params[k].default]))
          args.forEach((a, i) => { if (keys[i]) p[keys[i]] = Number.isNaN(Number(a)) ? a.toUpperCase() : Number(a) })
          this.emit(this.makeEdit('verb', this.ids(), { verb: v.name, ...p }))
          return true
        }
        this.startFlow(() => this.flowVerb(v), v.name)
        return true
      }
    }
  }

  /** What was typed at a prompt: an option, a coordinate, a value. */
  private answerText(text: string) {
    const a = this.ask!
    if (!this.optPending && text.toLowerCase() === 'undo') { this.undoInCommand(); return }
    if (this.optPending) {
      const name = this.optPending
      const v = Number(text)
      if (Number.isNaN(v)) { this.cb.onLog(`${name} needs a number`); return }
      this.answer({ t: 'option', name, value: String(v) })
      return
    }
    // The underlined letter of an option, as in Rhino.
    if (/^[a-z]$/i.test(text)) {
      const o = this.promptOptions.find((k) => k.key !== undefined && k.name[k.key].toLowerCase() === text.toLowerCase())
      if (o) { this.chooseOption(o.name); return }
    }
    // Option=value, Option value, or an option's name alone.
    const opts = a.options ?? []
    const m = text.match(/^([a-z_]+)\s*[= ]\s*(.+)$/i)
    if (m) {
      const o = opts.find((k) => k.name.toLowerCase().startsWith(m[1].toLowerCase()))
      if (o) { this.answer({ t: 'option', name: o.name, value: m[2] }); return }
    }
    const asName = opts.find((k) => k.name.toLowerCase() === text.toLowerCase())
    if (asName) { this.chooseOption(asName.name); return }
    if (a.accept === 'text') { this.answer({ t: 'text', s: text }); return }
    if (a.want === 'point') {
      const p = this.parsePoint(text, a)
      if (p) { this.answer({ t: 'point', p }); return }
    }
    if (a.want === 'height' || a.accept === 'number') {
      const v = Number(text)
      if (Number.isNaN(v)) { this.cb.onLog('Type a number'); return }
      this.answer({ t: 'number', v })
      return
    }
    if (a.want === 'point') {
      const ang = text.match(/^<\s*(-?[\d.]+)$/)
      if (ang) { this.lock.angle = Number(ang[1]); this.publishPrompt(); return }
      const d = Number(text)
      if (!Number.isNaN(d) && a.from) { this.lock.dist = d; this.publishPrompt(); return }
      this.cb.onLog('Type x,y or @dx,dy, or a distance, or <angle')
      return
    }
    this.cb.onLog('Press Enter, or Esc to cancel')
  }

  private parsePoint(text: string, a: Ask): THREE.Vector3 | null {
    const m = text.match(/^(w)?\s*(@)?\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)(?:\s*,\s*(-?[\d.]+))?$/i)
    if (!m) return null
    const x = Number(m[3]), y = Number(m[4])
    const z = m[5] !== undefined ? Number(m[5]) : null
    const cp = this.cpOf(this.active)
    if (m[2]) {
      const from = a.from
      if (!from) return null
      if (m[1]) return from.clone().add(new THREE.Vector3(x, y, z ?? 0))
      return from.clone().add(cp.x.clone().multiplyScalar(x)).add(cp.y.clone().multiplyScalar(y)).add(Engine.normal(cp).multiplyScalar(z ?? 0))
    }
    if (m[1]) return new THREE.Vector3(x, y, z ?? a.elev ?? a.from?.z ?? 0)
    const p = this.fromCP(x, y, z ?? 0)
    // On a flat plane without a typed z, the point keeps the command's height, as a click would.
    if (z === null && Engine.flat(cp)) p.z = a.elev ?? (this.planar ? a.from?.z : undefined) ?? cp.o.z
    return p
  }

  // ---------------------------------------------------------------- command flows

  private clearDraft() {
    disposeTree(this.draftGroup)
    this.draftGroup.clear()
    this.dirty = true
  }

  private draftRing(ring: Ring, z: number, height?: number) {
    this.clearDraft()
    if (ring.length < 2) return
    const mat = new THREE.LineBasicMaterial({ color: this.col.draft, depthTest: false })
    const l = new THREE.LineSegments(ringLines([ring], z + 0.03), mat)
    l.renderOrder = 15
    onLayers(l, LAYER_ALL)
    this.draftGroup.add(l)
    if (height && ring.length >= 4) {
      const e = new THREE.LineSegments(new THREE.EdgesGeometry(prism([ring], z, height), 30), mat)
      e.renderOrder = 15
      onLayers(e, LAYER_ALL)
      this.draftGroup.add(e)
    }
    this.dirty = true
  }

  private clearGhost() {
    this.ghostTicket++
    window.clearTimeout(this.ghostTimer)
    disposeTree(this.ghostGroup)
    this.ghostGroup.clear()
    this.dirty = true
  }

  private drawGhost(ms: VMass[]) {
    disposeTree(this.ghostGroup)
    this.ghostGroup.clear()
    const was = new Map(this.masses.map((m) => [m.id, massKey(m)]))
    const mat = new THREE.LineBasicMaterial({ color: this.col.draft, depthTest: false })
    for (const m of ms) {
      if (was.get(m.id) === massKey(m)) continue
      const e = new THREE.LineSegments(new THREE.EdgesGeometry(massGeometry(m), 30), mat)
      e.renderOrder = 16
      onLayers(e, LAYER_ALL)
      this.ghostGroup.add(e)
    }
    this.dirty = true
  }

  private ghostEdit(edit: Edit) {
    const next = applyLocalModel(this.masses, this.curves, edit, this.ftf)
    if (!next) return
    this.drawGhost(next.masses)
    const was = new Map(this.curves.map((c) => [c.id, JSON.stringify(c.points)]))
    const mat = new THREE.LineBasicMaterial({ color: this.col.draft, depthTest: false })
    for (const c of next.curves) {
      if (was.get(c.id) === JSON.stringify(c.points)) continue
      const g = new THREE.BufferGeometry().setFromPoints(c.points.map((q) => new THREE.Vector3(q[0], q[1], q[2])))
      const l = c.closed ? new THREE.LineLoop(g, mat) : new THREE.Line(g, mat)
      l.renderOrder = 16
      onLayers(l, LAYER_ALL)
      this.ghostGroup.add(l)
    }
  }

  private *getObjects(what: string, min = 1): Generator<Ask, string[], Answer> {
    while (this.selected.size < min) {
      const a: Answer = yield { prompt: `Select objects to ${what}, then Enter`, want: 'pick', allowEnter: true }
      if (a.t === 'enter' && this.selected.size < min) {
        this.cb.onLog(min > 1 ? `Needs at least ${min} objects` : 'Nothing selected')
        return []
      }
    }
    return this.ids()
  }

  private addMass(ring: Ring, base: number, h: number) {
    const floors = Math.max(1, Math.round(h / this.ftf))
    const id = this.freshId()
    this.clearDraft()
    this.emit(this.makeEdit('add', [], { mass_id: id, footprint: [closeCcw(ring)], floors, base_storeys: Math.max(0, Math.round(base / this.ftf)) }))
    this.select([id])
    this.cb.onLog(`Added ${id}: ${floors} storeys`)
  }

  private *flowHeight(ring: Ring, base: number): Generator<Ask, void, Answer> {
    const at = new THREE.Vector3(ring[0][0], ring[0][1], base)
    const a: Answer = yield {
      prompt: `Height in metres, in steps of ${this.ftf} m storeys`, want: 'height', base: at, accept: 'number',
      hover: (_p, h) => { if (h) { this.draftRing(closeCcw(ring), base, h); this.cb.onPrompt({ text: `Height ${h.toFixed(1)} m = ${Math.round(h / this.ftf)} storeys`, options: [], active: true }) } },
    }
    if (a.t === 'number' && a.v > 0) this.addMass(ring, base, a.v)
  }

  private *flowBox(): Flow {
    const a: Answer = yield { prompt: 'First corner of the plan', want: 'point' }
    if (a.t !== 'point') return
    const p0 = a.p
    const ring = (q: THREE.Vector3): Ring => {
      const u = this.toBase(p0), w = this.toBase(q)
      const c = (x: number, y: number): [number, number] => { const k = this.fromBase(x, y); return [k.x, k.y] }
      return [c(u.x, u.y), c(w.x, u.y), c(w.x, w.y), c(u.x, w.y), c(u.x, u.y)]
    }
    const b: Answer = yield { prompt: 'Other corner, or @dx,dy', want: 'point', from: p0, hover: (q) => { if (q) this.draftRing(ring(q), p0.z) } }
    if (b.t !== 'point') return
    yield* this.flowHeight(ring(b.p).slice(0, 4), p0.z)
  }

  /** The plane a curve is drawn on: the active view's construction plane, as in Rhino. Top and
   * Perspective draw in plan; Front and Right draw upright. */
  private drawPlane(): { u: THREE.Vector3; v: THREE.Vector3; flat: boolean } {
    const cp = this.cpOf(this.active)
    return { u: cp.x.clone(), v: cp.y.clone(), flat: Engine.flat(cp) }
  }

  private draftLine(pts: THREE.Vector3[], closed = false) {
    this.clearDraft()
    if (pts.length < 2) return
    const mat = new THREE.LineBasicMaterial({ color: this.col.draft, depthTest: false })
    const g = new THREE.BufferGeometry().setFromPoints(pts)
    const l = closed ? new THREE.LineLoop(g, mat) : new THREE.Line(g, mat)
    l.renderOrder = 15
    onLayers(l, LAYER_ALL)
    this.draftGroup.add(l)
    this.dirty = true
  }

  /** A curve made by a drawing command, kept in the model and selected, as Rhino does. */
  private addCurve(pts: THREE.Vector3[], closed: boolean, circle?: [number, number, number, number]) {
    const id = this.freshId()
    this.clearDraft()
    const points: P3[] = pts.map((q) => [q.x, q.y, q.z])
    this.emit(this.makeEdit('curve', [], { curve_id: id, points, closed, ...(circle ? { circle } : {}) }))
    this.select([id])
    this.cb.onLog(`Added ${id}: ${closed ? 'a closed curve' : 'a curve'}`)
  }

  private *flowLine(): Flow {
    const a: Answer = yield { prompt: 'Start of line', want: 'point' }
    if (a.t !== 'point') return
    const b: Answer = yield { prompt: 'End of line', want: 'point', from: a.p, hover: (q) => { if (q) this.draftLine([a.p, q]) } }
    if (b.t !== 'point' || b.p.distanceTo(a.p) < 1e-6) return
    this.addCurve([a.p, b.p], false)
  }

  private *flowPolyline(): Flow {
    const pts: THREE.Vector3[] = []
    while (true) {
      const last = pts.at(-1)
      const a: Answer = yield {
        prompt: pts.length ? `Next point of polyline. Press Enter when done (${pts.length} so far)` : 'Start of polyline',
        want: 'point', from: last, allowEnter: pts.length >= 2,
        elev: pts[0]?.z,
        options: pts.length >= 3 ? [{ name: 'Close', value: '' }] : [],
        optionKinds: pts.length >= 3 ? { Close: ['Yes'] } : {},
        hover: (q) => { if (pts.length && q) this.draftLine([...pts, q]) },
      }
      if (a.t === 'enter') { if (pts.length >= 2) this.addCurve(pts, false); return }
      if (a.t === 'option' && a.name === 'Close') { this.addCurve(pts, true); return }
      if (a.t !== 'point') return
      // Clicking the start point again closes the polyline.
      if (pts.length >= 3 && a.p.distanceTo(pts[0]) < 0.01) { this.addCurve(pts, true); return }
      if (last && a.p.distanceTo(last) < 1e-6) continue
      pts.push(a.p)
    }
  }

  private *flowRectangle(): Flow {
    const a: Answer = yield { prompt: 'First corner of rectangle', want: 'point' }
    if (a.t !== 'point') return
    const p0 = a.p
    const { u, v } = this.drawPlane()
    const corners = (q: THREE.Vector3) => {
      const d = q.clone().sub(p0)
      const du = u.clone().multiplyScalar(d.dot(u)), dv = v.clone().multiplyScalar(d.dot(v))
      return [p0.clone(), p0.clone().add(du), p0.clone().add(du).add(dv), p0.clone().add(dv)]
    }
    const b: Answer = yield { prompt: 'Other corner, or @dx,dy', want: 'point', from: p0, hover: (q) => { if (q) this.draftLine(corners(q), true) } }
    if (b.t !== 'point') return
    const cs = corners(b.p)
    if (cs[1].distanceTo(cs[0]) < 1e-6 || cs[3].distanceTo(cs[0]) < 1e-6) { this.cb.onLog('The rectangle has no area'); return }
    this.addCurve(cs, true)
  }

  private *flowCircle(): Flow {
    const a: Answer = yield { prompt: 'Center of circle', want: 'point' }
    if (a.t !== 'point') return
    const c = a.p
    const { u, v, flat } = this.drawPlane()
    const around = (r: number) => Array.from({ length: 32 }, (_, i) => {
      const t = (i / 32) * Math.PI * 2
      return c.clone().add(u.clone().multiplyScalar(r * Math.cos(t))).add(v.clone().multiplyScalar(r * Math.sin(t)))
    })
    const radiusTo = (q: THREE.Vector3) => { const d = q.clone().sub(c); return Math.hypot(d.dot(u), d.dot(v)) }
    const b: Answer = yield { prompt: 'Radius', want: 'point', from: c, accept: 'number', hover: (q) => { if (q) this.draftLine(around(radiusTo(q)), true) } }
    const r = b.t === 'number' ? b.v : b.t === 'point' ? radiusTo(b.p) : 0
    if (r <= 0) return
    this.addCurve(around(r), true, flat ? [c.x, c.y, c.z, r] : undefined)
  }

  /** A plane from what is under the cursor: a face of a mass, or a flat closed curve. */
  private planeAt(v: View, x: number, y: number): { o: THREE.Vector3; x: THREE.Vector3; y: THREE.Vector3; name: string } | null {
    const cid = this.pickCurve(v, x, y)
    const c = cid ? this.curves.find((k) => k.id === cid) : null
    if (c && c.closed && c.points.length >= 3) {
      const pts = c.points.map((q) => new THREE.Vector3(q[0], q[1], q[2]))
      const o = pts[0]
      for (let i = 1; i < pts.length; i++) for (let j = i + 1; j < pts.length; j++) {
        const a = pts[i].clone().sub(o), b = pts[j].clone().sub(o)
        const n = a.clone().cross(b)
        if (n.length() < 1e-6) continue
        if (pts.some((q) => Math.abs(q.clone().sub(o).dot(n.clone().normalize())) > 1e-6)) return null
        const ax = a.normalize()
        return { o, x: ax, y: n.normalize().cross(ax).normalize(), name: 'Object' }
      }
    }
    const f = this.pickFace(v, x, y)
    if (!f) return null
    if (f.kind === 'top') return { o: f.mid, x: this.cpX, y: this.cpY, name: 'Object' }
    const ax = f.b.clone().setZ(f.a.z).sub(f.a).normalize()
    return { o: f.a.clone(), x: ax, y: new THREE.Vector3(0, 0, 1), name: 'Object' }
  }

  /** CPlane, as in Rhino: the active view's construction plane. A point moves its origin; the
   * options make a new plane from three points, raise it, take it from a face or a flat curve, put
   * it back to the world or the lot, or go back to the one before. */
  private *flowCPlane(): Flow {
    const v = this.active ?? this.views[1]
    const acts = ['3Point', 'Elevation', 'Object', 'World', 'Lot', 'Previous']
    const a: Answer = yield {
      prompt: `CPlane origin of ${v.title}`, want: 'point',
      options: acts.map((name) => ({ name, value: '' })), optionKinds: Object.fromEntries(acts.map((k) => [k, ['go']])),
    }
    const cur = this.cpOf(v)
    if (a.t === 'point') { this.setViewCP(v, { ...cur, name: cur.name.includes('origin') ? cur.name : `${cur.name}, origin moved`, o: a.p }); return }
    if (a.t !== 'option') return
    if (a.name === 'Previous') {
      const prev = v.cpPrev.pop()
      if (!prev) { this.cb.onLog('No previous construction plane'); return }
      v.cp = prev
      this.snapCache = null; this.pushState(); this.dirty = true
      this.cb.onLog(`Construction plane of ${v.title}: ${prev.name}`)
      return
    }
    if (a.name === 'Lot') { this.setViewCP(v, this.stdCP(v.kind, this.lotFrame())); return }
    if (a.name === 'World') {
      const w: Answer = yield { prompt: 'World plane', want: 'enter', options: ['Top', 'Front', 'Right'].map((name) => ({ name, value: '' })), optionKinds: { Top: ['go'], Front: ['go'], Right: ['go'] } }
      if (w.t !== 'option') return
      const r = this.siteRing.length ? this.ringCentre(this.siteRing) : new THREE.Vector3()
      const frame = { o: new THREE.Vector3(Math.round(r.x), Math.round(r.y), 0), x: new THREE.Vector3(1, 0, 0), y: new THREE.Vector3(0, 1, 0), name: 'World' }
      this.setViewCP(v, this.stdCP(w.name.toLowerCase() as ViewKind, frame))
      return
    }
    if (a.name === 'Elevation') {
      const e: Answer = yield { prompt: 'Elevation, along the plane\'s normal', want: 'enter', accept: 'number' }
      if (e.t !== 'number') return
      this.setViewCP(v, { ...cur, name: `${cur.name}, raised ${e.v} m`, o: cur.o.clone().add(Engine.normal(cur).multiplyScalar(e.v)) })
      return
    }
    if (a.name === 'Object') {
      const f: Answer = yield { prompt: 'Click a face of a mass, or a flat closed curve', want: 'face' }
      if (f.t === 'face') this.setViewCP(v, { name: 'Object', o: f.o, x: f.x, y: f.y })
      return
    }
    // 3Point: origin, a point on the x axis, a point on the plane's positive y side.
    const o: Answer = yield { prompt: 'CPlane origin', want: 'point' }
    if (o.t !== 'point') return
    const xa: Answer = yield { prompt: 'X axis direction', want: 'point', from: o.p, hover: (q) => { if (q) this.draftLine([o.p, q]) } }
    if (xa.t !== 'point' || xa.p.distanceTo(o.p) < 1e-6) { this.clearDraft(); return }
    const ax = xa.p.clone().sub(o.p).normalize()
    const ya: Answer = yield { prompt: 'Orientation of the plane: a point on its y side', want: 'point', from: o.p, hover: (q) => { if (q) this.draftLine([xa.p, o.p, q]) } }
    this.clearDraft()
    if (ya.t !== 'point') return
    const d = ya.p.clone().sub(o.p)
    const ay = d.sub(ax.clone().multiplyScalar(d.dot(ax)))
    if (ay.length() < 1e-6) { this.cb.onLog('The three points are in a line'); return }
    this.setViewCP(v, { name: '3Point', o: o.p.clone(), x: ax, y: ay.normalize() })
  }

  /** ExtrudeCrv, as in Rhino: pick closed curves, then the extrusion distance. Masses rise in whole
   * storeys. DeleteInput=No keeps the curves, which is Rhino's default. */
  private *flowExtrudeCrv(): Flow {
    const isCurve = (id: string) => this.curves.some((c) => c.id === id)
    this.select(this.ids().filter(isCurve))
    while (!this.selected.size) {
      const a: Answer = yield { prompt: 'Select closed curves to extrude, then Enter', want: 'pick', allowEnter: true }
      if (a.t === 'enter' && !this.selected.size) { this.cb.onLog('Nothing selected'); return }
      this.select(this.ids().filter(isCurve))
    }
    const ids = this.ids()
    const cs = this.curves.filter((c) => ids.includes(c.id))
    const open = cs.filter((c) => !c.closed).map((c) => c.id)
    if (open.length) { this.cb.onLog(`${open.join(', ')}: open curves would make surfaces; Multitude models solids, so select closed curves`); return }
    let deleteInput = 'No'
    const level = (c: VCurve) => c.points.every((q) => Math.abs(q[2] - c.points[0][2]) < 1e-6)
    if (!cs.every(level)) {
      // Upright or tilted: along the curve plane's normal, by a distance in metres (Rhino).
      while (true) {
        const a: Answer = yield { prompt: 'Extrusion distance in metres', want: 'enter', accept: 'number', options: [{ name: 'DeleteInput', value: deleteInput }], optionKinds: { DeleteInput: ['No', 'Yes'] } }
        if (a.t === 'option' && a.name === 'DeleteInput') { deleteInput = a.value; continue }
        if (a.t !== 'number' || a.v === 0) return
        const newIds = ids.map(() => this.freshId())
        this.emit(this.makeEdit('extrude', ids, { distance: a.v, floors: Math.max(1, Math.round(Math.abs(a.v) / this.ftf)), new_ids: newIds, delete_input: deleteInput === 'Yes' }))
        this.select(newIds)
        return
      }
    }
    const base = cs[0].points[0]
    const at = new THREE.Vector3(base[0], base[1], base[2])
    while (true) {
      const a: Answer = yield {
        prompt: `Extrusion distance, in steps of ${this.ftf} m storeys`, want: 'height', base: at, accept: 'number',
        options: [{ name: 'DeleteInput', value: deleteInput }], optionKinds: { DeleteInput: ['No', 'Yes'] },
        hover: (_p, h) => {
          if (!h) return
          this.clearDraft()
          const mat = new THREE.LineBasicMaterial({ color: this.col.draft, depthTest: false })
          for (const c of cs) {
            const ring: Ring = [...c.points.map((q) => [q[0], q[1]] as [number, number]), [c.points[0][0], c.points[0][1]]]
            const e = new THREE.LineSegments(new THREE.EdgesGeometry(prism([ringArea(ring) < 0 ? ring.reverse() : ring], c.points[0][2], h), 30), mat)
            e.renderOrder = 15
            onLayers(e, LAYER_ALL)
            this.draftGroup.add(e)
          }
          this.dirty = true
          this.cb.onPrompt({ text: `Distance ${h.toFixed(1)} m = ${Math.max(1, Math.round(h / this.ftf))} storeys`, options: [], active: true })
        },
      }
      if (a.t === 'option' && a.name === 'DeleteInput') { deleteInput = a.value; continue }
      if (a.t !== 'number' || a.v <= 0) { this.clearDraft(); return }
      const floors = Math.max(1, Math.round(a.v / this.ftf))
      const newIds = ids.map(() => this.freshId())
      this.clearDraft()
      this.emit(this.makeEdit('extrude', ids, { floors, new_ids: newIds, delete_input: deleteInput === 'Yes' }))
      this.select(newIds)
      return
    }
  }

  private *flowMove(copying: boolean): Flow {
    const ids = yield* this.getObjects(copying ? 'copy' : 'move')
    if (!ids.length) return
    const a: Answer = yield { prompt: `Point to ${copying ? 'copy' : 'move'} from`, want: 'point' }
    if (a.t !== 'point') return
    const from = a.p
    const editFor = (q: THREE.Vector3, names?: string[]) => {
      const dk = Math.round((q.z - from.z) / this.ftf)
      return copying
        ? this.makeEdit('copy', ids, { dx: q.x - from.x, dy: q.y - from.y, dstoreys: dk, new_ids: names ?? ids.map((_, i) => `ghost${i}`) })
        : this.makeEdit('move', ids, { dx: q.x - from.x, dy: q.y - from.y, dstoreys: dk })
    }
    while (true) {
      const b: Answer = yield {
        prompt: copying ? 'Point to copy to; Enter when done' : 'Point to move to', want: 'point', from, allowEnter: copying,
        hover: (q) => { if (q) this.ghostEdit(editFor(q)) },
      }
      if (b.t !== 'point') return
      this.clearGhost()
      this.emit(copying ? editFor(b.p, ids.map(() => this.freshId())) : editFor(b.p))
      if (!copying) return
    }
  }

  private *flowRotate(): Flow {
    const ids = yield* this.getObjects('rotate')
    if (!ids.length) return
    const a: Answer = yield { prompt: 'Centre of rotation', want: 'point' }
    if (a.t !== 'point') return
    const c = a.p
    const edit = (ang: number) => this.makeEdit('rotate', ids, { angle: ang, ox: c.x, oy: c.y })
    const b: Answer = yield { prompt: 'Angle in degrees, or first reference point', want: 'point', from: c, accept: 'number' }
    if (b.t === 'number') { this.emit(edit(b.v)); return }
    if (b.t !== 'point') return
    const a0 = Math.atan2(b.p.y - c.y, b.p.x - c.x)
    const angleTo = (q: THREE.Vector3) => ((Math.atan2(q.y - c.y, q.x - c.x) - a0) * 180) / Math.PI
    const d: Answer = yield { prompt: 'Second reference point', want: 'point', from: c, accept: 'number', hover: (q) => { if (q) this.ghostEdit(edit(angleTo(q))) } }
    this.clearGhost()
    if (d.t === 'number') this.emit(edit(d.v))
    else if (d.t === 'point') this.emit(edit(angleTo(d.p)))
  }

  private *flowScale(oneWay: boolean): Flow {
    const ids = yield* this.getObjects('scale')
    if (!ids.length) return
    const a: Answer = yield { prompt: 'Point to scale from', want: 'point' }
    if (a.t !== 'point') return
    const o = a.p
    const cpDeg = (this.cpAngle * 180) / Math.PI
    const make = (f: number, deg: number) => this.makeEdit('scale', ids, { fu: f, fv: oneWay ? 1 : f, ox: o.x, oy: o.y, angle: deg })
    const b: Answer = yield { prompt: 'Scale factor, or first reference point', want: 'point', from: o, accept: 'number' }
    if (b.t === 'number') { if (b.v > 0) this.emit(make(b.v, cpDeg)); return }
    if (b.t !== 'point') return
    const r1 = Math.max(0.01, Math.hypot(b.p.x - o.x, b.p.y - o.y))
    const deg = oneWay ? (Math.atan2(b.p.y - o.y, b.p.x - o.x) * 180) / Math.PI : cpDeg
    const factor = (q: THREE.Vector3) => Math.max(0.01, Math.hypot(q.x - o.x, q.y - o.y) / r1)
    const d: Answer = yield { prompt: 'Second reference point', want: 'point', from: o, accept: 'number', hover: (q) => { if (q) this.ghostEdit(make(factor(q), deg)) } }
    this.clearGhost()
    if (d.t === 'number') this.emit(make(d.v, deg))
    else if (d.t === 'point') this.emit(make(factor(d.p), deg))
  }

  private *flowMirror(): Flow {
    const ids = yield* this.getObjects('mirror')
    if (!ids.length) return
    let copy = 'Yes'
    const options = () => [{ name: 'Copy', value: copy }]
    let a: Answer
    while (true) {
      a = yield { prompt: 'Start of the mirror line', want: 'point', options: options(), optionKinds: { Copy: ['Yes', 'No'] } }
      if (a.t === 'option') { copy = a.value; continue }
      break
    }
    if (a.t !== 'point') return
    const p0 = a.p
    const edit = (q: THREE.Vector3, names?: string[]) => this.makeEdit('mirror', ids, { ax: p0.x, ay: p0.y, bx: q.x, by: q.y, copy: copy === 'Yes', new_ids: names ?? ids.map((_, i) => `ghost${i}`) })
    const b: Answer = yield { prompt: 'End of the mirror line', want: 'point', from: p0, hover: (q) => { if (q && q.distanceTo(p0) > 0.01) this.ghostEdit(edit(q)) } }
    this.clearGhost()
    if (b.t === 'point') this.emit(edit(b.p, ids.map(() => this.freshId())))
  }

  private *flowStoreys(): Flow {
    const ids = yield* this.getObjects('change')
    if (!ids.length) return
    const a: Answer = yield { prompt: 'Storeys', want: 'enter', accept: 'number', allowEnter: true }
    if (a.t === 'number' && a.v >= 1) this.emit(this.makeEdit('storeys', ids, { floors: Math.round(a.v) }))
  }

  private *flowPushWall(): Flow {
    this.clearSub()
    let picked: SubPick | null = null
    while (!picked) {
      const a: Answer = yield { prompt: 'Click a wall or a roof in Perspective', want: 'point', bare: true, allowEnter: true }
      if (a.t !== 'point') return
      picked = this.lastClickFace
      if (!picked) this.cb.onLog('Nothing there. Click a wall or a roof in Perspective')
    }
    const chosen = picked
    queueMicrotask(() => this.showSub(chosen))
  }

  private get lastClickFace(): SubPick | null {
    const v = this.active
    if (!v || this.lastXY === null) return null
    return this.pickFace(v, this.lastXY[0], this.lastXY[1])
  }

  private lastXY: [number, number] | null = null
  private heldMasses: VMass[] | null = null

  private *flowDistance(): Flow {
    const a: Answer = yield { prompt: 'First point', want: 'point' }
    if (a.t !== 'point') return
    const b: Answer = yield { prompt: 'Second point', want: 'point', from: a.p, hover: (q) => { if (q) this.draftRing([[a.p.x, a.p.y], [q.x, q.y]], a.p.z) } }
    this.clearDraft()
    if (b.t === 'point') {
      const d = a.p.clone().sub(b.p), c = this.toCP(b.p).sub(this.toCP(a.p))
      this.cb.onLog(`Distance ${d.length().toFixed(3)} m (dx ${c.x.toFixed(3)}, dy ${c.y.toFixed(3)}, dz ${c.z.toFixed(3)})`)
    }
  }

  /** BooleanDifference and BooleanSplit, as in Rhino: what to cut, Enter, what cuts it, Enter.
   * Any shape, any heights (v1.0.1); Difference deletes the cutters, Split keeps them. */
  private *flowDifference(kind: 'difference' | 'split'): Flow {
    const keep = yield* this.getObjects(kind === 'split' ? 'split' : 'cut')
    if (!keep.length) return
    this.select([])
    const a: Answer = yield { prompt: `Now select the masses to ${kind === 'split' ? 'split with' : 'cut away'}, then Enter`, want: 'pick', allowEnter: true }
    if (a.t !== 'enter') return
    const cutters = this.ids().filter((x) => !keep.includes(x))
    if (!cutters.length) { this.cb.onLog(`Nothing to ${kind === 'split' ? 'split' : 'cut'} with`); this.select(keep); return }
    this.emit(this.makeEdit(kind, keep, { cutters, exact: true }))
    this.select([])
  }

  private *flowUnion(): Flow {
    const ids = yield* this.getObjects('join', 2)
    if (ids.length < 2) return
    this.emit(this.makeEdit('union', ids, {}))
  }

  /** Ghost of any edit, worked out by the server (deformations, Booleans), after a short pause. */
  private serverGhost(edit: Edit) {
    window.clearTimeout(this.ghostTimer)
    const ticket = ++this.ghostTicket
    this.ghostTimer = window.setTimeout(() => {
      this.cb.previewEdit(edit).then((ms) => { if (ms && ticket === this.ghostTicket && this.flow) this.drawGhost(ms) }, () => undefined)
    }, 80)
  }

  private *axisPoints(start: string, end: string): Generator<Ask, [THREE.Vector3, THREE.Vector3] | null, Answer> {
    const a: Answer = yield { prompt: start, want: 'point' }
    if (a.t !== 'point') return null
    const b: Answer = yield { prompt: end, want: 'point', from: a.p, hover: (q) => { if (q) this.draftLine([a.p, q]) } }
    if (b.t !== 'point' || b.p.distanceTo(a.p) < 1e-6) { this.clearDraft(); return null }
    return [a.p, b.p]
  }

  /** Twist, as in Rhino: objects, the axis, then an angle typed or between two reference points. */
  private *flowTwist(): Flow {
    const ids = yield* this.getObjects('twist')
    if (!ids.length) return
    const ax = yield* this.axisPoints('Start of twist axis', 'End of twist axis')
    if (!ax) return
    const [A, B] = ax
    const make = (deg: number) => this.makeEdit('twist', ids, { a: xyz(A), b: xyz(B), angle: deg })
    const c: Answer = yield { prompt: 'Angle or first reference point', want: 'point', from: B, accept: 'number' }
    let deg = NaN
    if (c.t === 'number') deg = c.v
    else if (c.t === 'point') {
      const d: Answer = yield { prompt: 'Second reference point', want: 'point', from: B, accept: 'number', hover: (q) => { if (q) this.serverGhost(make(angleAbout(A, B, c.p, q))) } }
      deg = d.t === 'number' ? d.v : d.t === 'point' ? angleAbout(A, B, c.p, d.p) : NaN
    }
    this.clearGhost(); this.clearDraft()
    if (Number.isFinite(deg) && Math.abs(deg) > 1e-6) this.emit(make(deg))
  }

  /** Bend, as in Rhino: objects, the spine, then a point the spine bends toward. The spine keeps
   * its length and becomes an arc leaving its start in the same direction. */
  private *flowBend(): Flow {
    const ids = yield* this.getObjects('bend')
    if (!ids.length) return
    const ax = yield* this.axisPoints('Start of spine', 'End of spine')
    if (!ax) return
    const [A, B] = ax
    const make = (P: THREE.Vector3) => {
      const L = B.distanceTo(A), u = B.clone().sub(A).normalize(), w = P.clone().sub(A)
      const s = w.dot(u), perp = w.clone().sub(u.clone().multiplyScalar(s)), t = perp.length()
      if (t < 1e-6) return null
      const R = (s * s + t * t) / (2 * t)
      return this.makeEdit('bend', ids, { a: xyz(A), b: xyz(B), toward: xyz(perp.normalize()), angle: (L / R) * 180 / Math.PI })
    }
    const c: Answer = yield { prompt: 'Point to bend through', want: 'point', from: A, hover: (q) => { const e = q && make(q); if (e) this.serverGhost(e) } }
    this.clearGhost(); this.clearDraft()
    const e = c.t === 'point' ? make(c.p) : null
    if (e) this.emit(e)
  }

  /** Taper, as in Rhino: objects, the axis, a starting distance and an end distance; Flat=Yes
   * narrows in one direction only, the direction of the starting point. */
  private *flowTaper(): Flow {
    const ids = yield* this.getObjects('taper')
    if (!ids.length) return
    const ax = yield* this.axisPoints('Start of taper axis', 'End of taper axis')
    if (!ax) return
    const [A, B] = ax
    const u = B.clone().sub(A).normalize()
    const off = (q: THREE.Vector3, at: THREE.Vector3) => { const w = q.clone().sub(at); return w.sub(u.clone().multiplyScalar(w.dot(u))) }
    let flat = 'No'
    let r0 = NaN
    let dir = this.cpOf(this.active).x.clone()
    while (true) {
      const c: Answer = yield { prompt: 'Starting distance', want: 'point', from: A, accept: 'number', options: [{ name: 'Flat', value: flat }], optionKinds: { Flat: ['No', 'Yes'] } }
      if (c.t === 'option') { flat = c.value; continue }
      if (c.t === 'number') r0 = c.v
      else if (c.t === 'point') { const o = off(c.p, A); r0 = o.length(); if (r0 > 1e-6) dir = o.normalize() }
      break
    }
    if (!(r0 > 0)) { this.clearDraft(); return }
    const make = (r1: number) => this.makeEdit('taper', ids, { a: xyz(A), b: xyz(B), f0: 1, f1: r1 / r0, ...(flat === 'Yes' ? { flat: xyz(dir) } : {}) })
    const d: Answer = yield { prompt: 'End distance', want: 'point', from: B, accept: 'number', hover: (q) => { if (q) { const r1 = off(q, B).length(); if (r1 > 1e-6) this.serverGhost(make(r1)) } } }
    const r1 = d.t === 'number' ? d.v : d.t === 'point' ? off(d.p, B).length() : NaN
    this.clearGhost(); this.clearDraft()
    if (r1 > 0) this.emit(make(r1))
  }

  /** Shear, as in Rhino: objects, an origin and a reference point on the base line, then the
   * angle (typed, or to a second reference point). Points slide along the base line in proportion
   * to their distance from it, across it in the active construction plane. */
  private *flowShear(): Flow {
    const ids = yield* this.getObjects('shear')
    if (!ids.length) return
    const ax = yield* this.axisPoints('Origin point', 'Reference point')
    if (!ax) return
    const [O, R] = ax
    const along = R.clone().sub(O).normalize()
    const n = Engine.normal(this.cpOf(this.active))
    const by = n.clone().cross(along).normalize()
    if (by.length() < 1e-6) { this.clearDraft(); this.cb.onLog('The base line runs along the plane normal'); return }
    const make = (deg: number) => this.makeEdit('shear', ids, { origin: xyz(O), along: xyz(along), by: xyz(by), angle: deg })
    const toDeg = (q: THREE.Vector3) => { const w = q.clone().sub(O); return Math.atan2(w.dot(along), w.dot(by)) * 180 / Math.PI }
    const c: Answer = yield { prompt: 'Shear angle, or a point', want: 'point', from: O, accept: 'number', hover: (q) => { if (q) { const a = toDeg(q); if (Math.abs(a) < 89) this.serverGhost(make(a)) } } }
    const deg = c.t === 'number' ? c.v : c.t === 'point' ? toDeg(c.p) : NaN
    this.clearGhost(); this.clearDraft()
    if (Number.isFinite(deg) && Math.abs(deg) > 1e-6 && Math.abs(deg) < 89) this.emit(make(deg))
  }

  /** Array, as in Rhino: how many along x, y and up, then the spacings, in the active plane's
   * plan directions (the lot frame when the plane stands upright). */
  private *flowArray(): Flow {
    const ids = yield* this.getObjects('array')
    if (!ids.length) return
    const ask = (prompt: string) => ({ prompt, want: 'enter' as const, accept: 'number' as const, allowEnter: true })
    const counts: number[] = []
    for (const k of ['X', 'Y', 'Z']) {
      const a: Answer = yield ask(`Number in ${k} direction <1>`)
      if (a.t === 'enter') counts.push(1)
      else if (a.t === 'number' && a.v >= 1) counts.push(Math.round(a.v))
      else return
    }
    const spacing = [0, 0, 0]
    for (const [i, k] of ['X', 'Y', 'Z'].entries()) {
      if (counts[i] < 2) continue
      const a: Answer = yield ask(`${k} spacing in metres`)
      if (a.t !== 'number') return
      spacing[i] = a.v
    }
    const cp = this.cpOf(this.active)
    const [x, y] = Engine.flat(cp) ? [cp.x, cp.y] : [this.cpX, this.cpY]
    this.emit(this.makeEdit('array', ids, { nx: counts[0], ny: counts[1], nz: counts[2], x: [x.x, x.y], y: [y.x, y.y], sx: spacing[0], sy: spacing[1], sz: spacing[2] }))
  }

  /** The value for a gumball handle that was clicked rather than dragged. */
  private *flowHandleValue(mode: string): Flow {
    const name = mode.split('-')[1]
    const ids = this.ids()
    const o = this.gumball.position.clone()
    const label = mode === 'rotate-z' ? 'Angle in degrees' : mode === 'move-wall' ? 'Distance to push the wall (minus pulls it in)'
      : mode === 'move-topz' || name === 'z' ? 'Storeys' : mode.startsWith('scale') ? 'Scale factor' : `Distance along ${name.toUpperCase()}`
    const a: Answer = yield { prompt: label, want: 'enter', accept: 'number', allowEnter: true }
    if (a.t !== 'number') return
    const v = a.v
    const axis = name === 'x' ? this.cpX : this.cpY
    const s = this.sub
    if (mode === 'rotate-z') this.emit(this.makeEdit('rotate', ids, { angle: v, ox: o.x, oy: o.y }))
    else if (mode === 'move-wall' && s) { this.emit(this.makeEdit('wall', [s.id], { mx: s.mid.x, my: s.mid.y, nx: s.normal.x, ny: s.normal.y, distance: v })); this.clearSub() }
    else if (mode === 'move-topz' && s) { this.emit(this.makeEdit('storeys', [s.id], { delta: Math.round(v) })); this.clearSub() }
    else if (mode === 'move-z') this.emit(this.makeEdit('move', ids, { dx: 0, dy: 0, dstoreys: Math.round(v) }))
    else if (mode === 'scale-z') this.emit(this.makeEdit('storeys', ids, { delta: Math.round(v) }))
    else if (mode.startsWith('move')) { const d = axis.multiplyScalar(v); this.emit(this.makeEdit('move', ids, { dx: d.x, dy: d.y, dstoreys: 0 })) }
    else if (v > 0) this.emit(this.makeEdit('scale', ids, { fu: name === 'x' ? v : 1, fv: name === 'y' ? v : 1, ox: o.x, oy: o.y, angle: (this.cpAngle * 180) / Math.PI }))
  }

  /** A spatial verb, one question at a time: pick the side or corner by pointing at it, change
   * any value by typing or clicking it, watch the ghost, press Enter or click to apply. */
  private *flowVerb(spec: VerbInfo): Flow {
    const ids = yield* this.getObjects(spec.name, spec.multi ? 2 : 1)
    if (!ids.length) return
    // cplane_deg is not asked for: it records the active view's CPlane, which Align=cplane follows.
    const keys = Object.keys(spec.params).filter((k) => k !== 'cplane_deg')
    const params: Record<string, number | string> = Object.fromEntries(Object.keys(spec.params).map((k) => [k, spec.params[k].default]))
    if ('cplane_deg' in spec.params) {
      const x = this.cpOf(this.active).x
      params.cplane_deg = Math.round(((Math.atan2(x.y, x.x) * 180) / Math.PI) * 1e6) / 1e6
    }
    const dirKey = keys.find((k) => k === 'corner' || k === 'side' || k === 'direction')
    const kinds: Record<string, 'number' | string[]> = Object.fromEntries(keys.map((k) => {
      const d = spec.params[k].default
      if (typeof d === 'number') return [k, 'number']
      if (k === 'corner') return [k, ['NE', 'NW', 'SW', 'SE']]
      if (k === 'side' || k === 'direction') return [k, ['N', 'E', 'S', 'W']]
      if (k === 'axis') return [k, ['long', 'short']]
      if (k === 'align') return [k, ['world', 'mass', 'cplane']]
      if (k === 'cut') return [k, ['building', 'mass']]
      return [k, [String(d)]]
    }))
    const centre = () => {
      const ms = this.masses.filter((m) => ids.includes(m.id))
      let x = 0, y = 0, n = 0
      for (const m of ms) { const c = this.ringCentre(m.footprint[0]); x += c.x; y += c.y; n++ }
      return new THREE.Vector3(x / Math.max(1, n), y / Math.max(1, n), 0)
    }
    const c0 = centre()
    const dirOf = (q: THREE.Vector3) => {
      const a = (Math.atan2(q.y - c0.y, q.x - c0.x) * 180) / Math.PI
      const pool = dirKey === 'corner' ? DIRS8.filter(([n]) => n.length === 2) : DIRS8.filter(([n]) => n.length === 1)
      let best = pool[0][0], bd = 1e9
      for (const [n, deg] of pool) { const d = Math.abs(((a - deg + 540) % 360) - 180); if (d < bd) { bd = d; best = n } }
      return best
    }
    const ghost = () => {
      window.clearTimeout(this.ghostTimer)
      const ticket = ++this.ghostTicket
      this.ghostTimer = window.setTimeout(() => {
        this.cb.previewVerb(spec.name, ids, { ...params }).then((ms) => { if (ms && ticket === this.ghostTicket && this.flow) this.drawGhost(ms) }, () => undefined)
      }, 60)
    }
    ghost()
    const typed = new Set<string>()
    while (true) {
      const options = keys.map((k) => ({ name: k, value: String(params[k]) }))
      const a: Answer = yield {
        prompt: `${spec.summary} ${dirKey ? 'Point at a ' + dirKey + ', click to apply' : 'Enter to apply'}`,
        want: dirKey ? 'point' : 'enter', bare: true, allowEnter: true, accept: 'text', options, optionKinds: kinds,
        hover: (q) => {
          if (!dirKey || !q) return
          const d = dirOf(q)
          if (d !== params[dirKey]) { params[dirKey] = d; this.publishPromptOptions(keys, params); ghost() }
        },
      }
      if (a.t === 'enter') break
      if (a.t === 'point') {
        if (dirKey) params[dirKey] = dirOf(a.p)
        break
      }
      if (a.t === 'option') {
        const n = Number(a.value)
        params[a.name] = typeof spec.params[a.name].default === 'number' && !Number.isNaN(n) ? n : a.value
        typed.add(a.name)
        ghost()
        continue
      }
      if (a.t === 'text') {
        // Bare values fill in order: "NE" the corner, then numbers the next number not yet set.
        const n = Number(a.s)
        if (Number.isNaN(n)) {
          const up = a.s.toUpperCase()
          const k = keys.find((x) => Array.isArray(kinds[x]) && (kinds[x] as string[]).some((o) => o.toUpperCase() === up))
          if (!k) { this.cb.onLog(`${a.s} is not one of this verb's values`); continue }
          params[k] = (kinds[k] as string[]).find((o) => o.toUpperCase() === up)!
          typed.add(k)
        } else {
          const k = keys.find((x) => kinds[x] === 'number' && !typed.has(x))
          if (!k) { this.cb.onLog('All values are set; press Enter'); continue }
          params[k] = n
          typed.add(k)
        }
        if (typed.size === keys.length) break
        ghost()
      }
    }
    this.clearGhost()
    this.emit(this.makeEdit('verb', ids, { verb: spec.name, ...params }))
  }

  private publishPromptOptions(keys: string[], params: Record<string, number | string>) {
    const a = this.ask
    if (!a) return
    a.options = keys.map((k) => ({ name: k, value: String(params[k]) }))
    this.publishPrompt()
  }
}

/** Give each option an underlined letter: its first letter if free, else its next capital, else
 * any letter of its name. Letters that are themselves one of the prompt's values (N, E, S, W for a
 * side) are never used, so typing them still gives the value. */
export function withKeys(options: PromptOption[], kinds?: Record<string, 'number' | string[]>): PromptOption[] {
  const taken = new Set<string>()
  for (const k of Object.values(kinds ?? {})) if (Array.isArray(k)) for (const v of k) if (v.length === 1) taken.add(v.toLowerCase())
  return options.map((o) => {
    const order = [0, ...[...o.name].flatMap((ch, i) => (i > 0 && ch >= 'A' && ch <= 'Z' ? [i] : [])), ...[...o.name].map((_, i) => i)]
    const key = order.find((i) => /[a-z]/i.test(o.name[i]) && !taken.has(o.name[i].toLowerCase()))
    if (key !== undefined) taken.add(o.name[key].toLowerCase())
    return { ...o, key }
  })
}

function planSign(r: Ring) {
  let a = 0
  for (let i = 0; i < r.length - 1; i++) a += r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1]
  return a
}

function closeCcw(ring: Ring): Ring {
  const pts = ring.slice()
  if (pts.length > 1 && pts[0][0] === pts.at(-1)![0] && pts[0][1] === pts.at(-1)![1]) pts.pop()
  let a = 0
  for (let i = 0; i < pts.length; i++) { const [x1, y1] = pts[i], [x2, y2] = pts[(i + 1) % pts.length]; a += x1 * y2 - x2 * y1 }
  if (a < 0) pts.reverse()
  return [...pts, pts[0]]
}

const xyz = (p: THREE.Vector3): [number, number, number] => [p.x, p.y, p.z]

/** Signed angle in degrees from p to q, turning about the axis a-b (right-hand rule). */
function angleAbout(a: THREE.Vector3, b: THREE.Vector3, p: THREE.Vector3, q: THREE.Vector3): number {
  const u = b.clone().sub(a).normalize()
  const flat = (r: THREE.Vector3) => { const w = r.clone().sub(a); return w.sub(u.clone().multiplyScalar(w.dot(u))) }
  const v1 = flat(p), v2 = flat(q)
  if (v1.length() < 1e-9 || v2.length() < 1e-9) return 0
  return Math.atan2(v1.clone().cross(v2).dot(u), v1.dot(v2)) * 180 / Math.PI
}

/** Does the screen segment a-b cross the box? (Ends inside are checked by the caller.) */
function segHitsBox(a: number[], b: number[], x0: number, y0: number, x1: number, y1: number): boolean {
  const edges: [number[], number[]][] = [[[x0, y0], [x1, y0]], [[x1, y0], [x1, y1]], [[x1, y1], [x0, y1]], [[x0, y1], [x0, y0]]]
  const cross = (p: number[], q: number[], r: number[], t: number[]) => {
    const d = (q[0] - p[0]) * (t[1] - r[1]) - (q[1] - p[1]) * (t[0] - r[0])
    if (Math.abs(d) < 1e-12) return false
    const u = ((r[0] - p[0]) * (t[1] - r[1]) - (r[1] - p[1]) * (t[0] - r[0])) / d
    const w = ((r[0] - p[0]) * (q[1] - p[1]) - (r[1] - p[1]) * (q[0] - p[0])) / d
    return u >= 0 && u <= 1 && w >= 0 && w <= 1
  }
  return edges.some(([r, t]) => cross(a, b, r, t))
}

function distToSeg(px: number, py: number, a: number[], b: number[]) {
  const dx = b[0] - a[0], dy = b[1] - a[1]
  const L2 = dx * dx + dy * dy
  const t = L2 ? Math.max(0, Math.min(1, ((px - a[0]) * dx + (py - a[1]) * dy) / L2)) : 0
  return Math.hypot(a[0] + t * dx - px, a[1] + t * dy - py)
}

function segCross(s: Seg, u: Seg): THREE.Vector3 | null {
  const r = s.b.clone().sub(s.a), q = u.b.clone().sub(u.a)
  const d = r.x * q.y - r.y * q.x
  if (Math.abs(d) < 1e-9) return null
  const wx = u.a.x - s.a.x, wy = u.a.y - s.a.y
  const t = (wx * q.y - wy * q.x) / d, v = (wx * r.y - wy * r.x) / d
  // Strictly inside both: a shared end is already an End snap.
  if (t <= 1e-6 || t >= 1 - 1e-6 || v <= 1e-6 || v >= 1 - 1e-6) return null
  return s.a.clone().add(r.multiplyScalar(t))
}
