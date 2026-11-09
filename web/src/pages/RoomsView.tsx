// The massing cut open, as a drawing: white slabs, glass walls, and each room's floor coloured by its
// result. Daylight is drawn point by point across the floor (the 0.6 m grid the study computes);
// energy and comfort have one number per room, so the whole room floor takes that colour. Colours
// come in ten bands from navy (low) to cream (high), the same in the 3D view, the legend and the
// tables. A slider cuts the building at a storey. Navigation as in the Design viewport (Rhino):
// drag or right-drag turns, Shift+drag or middle-drag pans, the wheel zooms. Point at a floor to read
// its room; the table beside it holds the same numbers, so nothing depends on colour or hover alone.
import { useEffect, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import type { LocalSite, RoomResult } from '../api'
import { BANDS } from '../bands'
import { type Layout, ROOM_W, wallPieces, windowRects } from '../windows'
import type { Mass } from '../contract/types'

export interface RoomScale {
  value: (r: RoomResult) => number
  /** Values across the room's floor, rows from the window inward; absent: the room's one value. */
  points?: (r: RoomResult) => number[][] | undefined
  lo: number
  hi: number
  title: string
  label: (r: RoomResult) => string
}

const BAND_RGB = BANDS.map((h) => new THREE.Color(h))

const SLAB = 0.25
const PAPER = 0xf3f3f1

function shapeOf(ring: number[][], ox: number, oy: number) {
  return new THREE.Shape(ring.map(([x, y]) => new THREE.Vector2(x - ox, y - oy)))
}

function slab(rings: number[][][], z: number, t: number, ox: number, oy: number): THREE.BufferGeometry {
  const s = shapeOf(rings[0], ox, oy)
  for (const h of rings.slice(1)) s.holes.push(new THREE.Path(h.map(([x, y]) => new THREE.Vector2(x - ox, y - oy))))
  const g = new THREE.ExtrudeGeometry(s, { depth: t, bevelEnabled: false })
  g.translate(0, 0, z)
  return g
}

// Every room's floor as one mesh. Vertices sit on the study's points, plus a row and column at the
// room's edges carrying the nearest point's value, so the colour fills the room to its walls. The
// shader bands the interpolated value, which draws the contours.
const heatVert = `
attribute float val;
varying float vVal;
varying float vZ;
void main() {
  vVal = val;
  vec4 w = modelMatrix * vec4(position, 1.0);
  vZ = w.z;
  gl_Position = projectionMatrix * viewMatrix * w;
}`
const heatFrag = `
uniform vec3 bands[${BANDS.length}];
uniform float cutZ;
varying float vVal;
varying float vZ;
void main() {
  if (vZ > cutZ) discard;
  int i = int(clamp(floor(clamp(vVal, 0.0, 1.0) * ${BANDS.length}.0), 0.0, ${BANDS.length - 1}.0));
  vec3 c = bands[0];
  for (int k = 1; k < ${BANDS.length}; k++) { if (k == i) c = bands[k]; }
  gl_FragColor = vec4(c, 1.0);
}`

function gridOf(r: RoomResult, scale: RoomScale): number[][] {
  const pts = scale.points?.(r)
  if (pts && pts.length && pts[0].length) return pts
  const v = scale.value(r)
  return [[v, v], [v, v]]
}

export function RoomsView({ rooms, masses, local, scale, layout = 'punched' }: { rooms: RoomResult[]; masses: Mass[]; local: LocalSite | null; scale: RoomScale; layout?: Layout }) {
  const host = useRef<HTMLDivElement>(null)
  const scaleRef = useRef(scale)
  scaleRef.current = scale
  const levels = useMemo(() => [...new Set(rooms.map((r) => r.storey))].sort((a, b) => a - b), [rooms])
  const [cut, setCut] = useState<number | null>(null)
  const top = levels.length ? levels[levels.length - 1] : 0
  const shown = cut === null || cut > top ? top : cut
  const api = useRef<{ paint: () => void; cut: (storey: number) => void } | null>(null)
  const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null)

  useEffect(() => {
    const el = host.current
    if (!el || !masses.length) return
    const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio))
    renderer.setClearColor(PAPER)
    el.appendChild(renderer.domElement)
    const scene = new THREE.Scene()
    const pts = masses.flatMap((m) => m.footprint[0] as unknown as number[][])
    const ox = pts.reduce((a, p) => a + p[0], 0) / pts.length
    const oy = pts.reduce((a, p) => a + p[1], 0) / pts.length
    const topZ = Math.max(...masses.map((m) => m.base_m + m.height_m))
    const reach = Math.max(...pts.map((p) => Math.hypot(p[0] - ox, p[1] - oy)), topZ, 20)
    scene.add(new THREE.HemisphereLight(0xffffff, 0xb8b8b4, 2.2))
    const sun = new THREE.DirectionalLight(0xffffff, 1.1); sun.position.set(-0.6, -0.9, 1.2); scene.add(sun)

    const slabMat = new THREE.MeshLambertMaterial({ color: 0xffffff, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 })
    const glassMat = new THREE.MeshLambertMaterial({ color: 0xd6dde2, transparent: true, opacity: 0.22, depthWrite: false, side: THREE.DoubleSide })
    const lineMat = new THREE.LineBasicMaterial({ color: 0x8c8c90 })
    const ctxMat = new THREE.MeshLambertMaterial({ color: 0xe2e2df })
    const ctxLine = new THREE.LineBasicMaterial({ color: 0xc4c4c0 })
    const disposables: { dispose: () => void }[] = [slabMat, glassMat, lineMat, ctxMat, ctxLine]
    // Storey by storey, so the cut can hide what is above it: [the storey's floor level, objects].
    const storeyParts: [number, THREE.Object3D[]][] = []
    for (const m of masses) {
      const rings = m.footprint as unknown as number[][][]
      const n = Math.max(1, m.floors)
      const ftf = m.height_m / n
      for (let i = 0; i < n; i++) {
        const z = m.base_m + i * ftf
        const parts: THREE.Object3D[] = []
        const g = slab(rings, z, SLAB, ox, oy); disposables.push(g)
        parts.push(new THREE.Mesh(g, slabMat))
        // Glass from this slab to the next, and the slab's edge drawn as lines, like a section.
        const wall: number[] = [], edge: number[] = []
        for (const ring of rings) {
          for (let k = 0; k < ring.length - 1; k++) {
            const [ax, ay] = [ring[k][0] - ox, ring[k][1] - oy]
            const [bx, by] = [ring[k + 1][0] - ox, ring[k + 1][1] - oy]
            const z0 = z + SLAB, z1 = z + ftf
            wall.push(ax, ay, z0, bx, by, z0, bx, by, z1, ax, ay, z0, bx, by, z1, ax, ay, z1)
            edge.push(ax, ay, z + SLAB, bx, by, z + SLAB, ax, ay, z, bx, by, z, ax, ay, z, ax, ay, z1)
          }
        }
        const wg = new THREE.BufferGeometry(); wg.setAttribute('position', new THREE.Float32BufferAttribute(wall, 3)); wg.computeVertexNormals()
        const eg = new THREE.BufferGeometry(); eg.setAttribute('position', new THREE.Float32BufferAttribute(edge, 3))
        disposables.push(wg, eg)
        parts.push(new THREE.Mesh(wg, glassMat), new THREE.LineSegments(eg, lineMat))
        parts.forEach((p) => scene.add(p))
        storeyParts.push([z, parts])
      }
      // The roof's edge only: the roof itself stays off, so the top floor can be read from above.
      const roof: number[] = []
      const zt = m.base_m + m.height_m
      for (const ring of rings) for (let k = 0; k < ring.length - 1; k++) roof.push(ring[k][0] - ox, ring[k][1] - oy, zt, ring[k + 1][0] - ox, ring[k + 1][1] - oy, zt)
      const rg = new THREE.BufferGeometry(); rg.setAttribute('position', new THREE.Float32BufferAttribute(roof, 3)); disposables.push(rg)
      const rl = new THREE.LineSegments(rg, lineMat); scene.add(rl)
      storeyParts.push([zt - ftf, [rl]])
    }
    for (const c of local?.context ?? []) {
      if (!c.footprint?.[0]?.length) continue
      if (!c.footprint[0].some((p) => Math.hypot(p[0] - ox, p[1] - oy) < 220)) continue
      const g = slab(c.footprint, 0, c.height_m ?? local?.unknown_height_m ?? 12, ox, oy); disposables.push(g)
      scene.add(new THREE.Mesh(g, ctxMat))
      const eg = new THREE.EdgesGeometry(g); disposables.push(eg)
      scene.add(new THREE.LineSegments(eg, ctxLine))
    }

    // Each room's share of the outside wall, drawn solid with its windows cut out (the brief's layout
    // and the room's ratio), a few centimetres proud of the glass. A share wider than one room
    // repeats the room's windows.
    const facadeMat = new THREE.MeshLambertMaterial({ color: 0xfbfbfa, side: THREE.DoubleSide })
    const winLine = new THREE.LineBasicMaterial({ color: 0x9aa3a8 })
    disposables.push(facadeMat, winLine)
    const byLevel = new Map<number, { tri: number[]; seg: number[] }>()
    for (const r of rooms) {
      const w = r.w ?? r.wall_m2 / Math.max(1e-6, r.h)
      const n = Math.max(1, Math.round(w / ROOM_W)), each = w / n, sx = each / ROOM_W
      const wins = windowRects(layout, r.wwr ?? 0.4).map(([a, b, c, d]) => [a * sx, b * sx, c, Math.min(d, r.h)] as [number, number, number, number])
      const pieces = wallPieces(wins, each, r.h)
      const lv = byLevel.get(r.z) ?? { tri: [], seg: [] }
      byLevel.set(r.z, lv)
      const at = (s: number, z: number) => [r.x - ox + r.dx * s + r.nx * 0.04, r.y - oy + r.dy * s + r.ny * 0.04, r.z + z]
      for (let k = 0; k < n; k++) {
        const s0 = -w / 2 + k * each
        for (const [a, b, c, d] of pieces) {
          const q = [at(s0 + a, c), at(s0 + b, c), at(s0 + b, d), at(s0 + a, d)]
          lv.tri.push(...q[0], ...q[1], ...q[2], ...q[0], ...q[2], ...q[3])
        }
        for (const [a, b, c, d] of wins) {
          const q = [at(s0 + a, c), at(s0 + b, c), at(s0 + b, d), at(s0 + a, d)]
          for (let e = 0; e < 4; e++) lv.seg.push(...q[e], ...q[(e + 1) % 4])
        }
      }
    }
    for (const [z, { tri, seg }] of byLevel) {
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(tri, 3)); g.computeVertexNormals()
      const l = new THREE.BufferGeometry(); l.setAttribute('position', new THREE.Float32BufferAttribute(seg, 3))
      disposables.push(g, l)
      const parts = [new THREE.Mesh(g, facadeMat), new THREE.LineSegments(l, winLine)]
      parts.forEach((x) => scene.add(x))
      storeyParts.push([z, parts])
    }

    // Room floors.
    const heatMat = new THREE.ShaderMaterial({
      uniforms: { bands: { value: BAND_RGB }, cutZ: { value: 1e9 } },
      vertexShader: heatVert, fragmentShader: heatFrag, side: THREE.DoubleSide,
    })
    const heat = new THREE.BufferGeometry()
    disposables.push(heatMat, heat)
    const heatMesh = new THREE.Mesh(heat, heatMat)
    scene.add(heatMesh)
    let faceRoom: number[] = []
    const build = () => {
      const s = scaleRef.current
      const pos: number[] = [], val: number[] = [], idx: number[] = []
      faceRoom = []
      const span = Math.max(1e-6, s.hi - s.lo)
      rooms.forEach((r, ri) => {
        const grid = gridOf(r, s)
        const rows = grid.length, cols = grid[0].length
        const w = r.w ?? r.wall_m2 / Math.max(1e-6, r.h)
        // Along the wall: the room's share of it; inward: from the wall's inner face to the room's depth.
        const us = [-w / 2, ...Array.from({ length: cols }, (_, k) => -w / 2 + ((k + 0.5) * w) / cols), w / 2]
        const q0 = 0.25, q1 = 0.25 + 6.0
        const qs = [q0, ...Array.from({ length: rows }, (_, k) => q0 + ((k + 0.5) * (q1 - q0)) / rows), q1]
        const base = pos.length / 3
        const z = r.z + SLAB + 0.03
        for (let j = 0; j < qs.length; j++) {
          for (let i = 0; i < us.length; i++) {
            const gv = grid[Math.min(rows - 1, Math.max(0, j - 1))][Math.min(cols - 1, Math.max(0, i - 1))]
            const f = (gv - s.lo) / span
            // In a narrow wing the rooms from opposite walls overlap in the middle. Lifting each point
            // by its value (up to 6 cm) shows the better one there instead of a flicker of both.
            pos.push(r.x - ox + r.dx * us[i] - r.nx * qs[j], r.y - oy + r.dy * us[i] - r.ny * qs[j], z + 0.06 * Math.max(0, Math.min(1, f)))
            val.push(f)
          }
        }
        const nu = us.length
        for (let j = 0; j < qs.length - 1; j++) {
          for (let i = 0; i < nu - 1; i++) {
            const a = base + j * nu + i, b = a + 1, c = a + nu, d = c + 1
            idx.push(a, b, d, a, d, c)
            faceRoom.push(ri, ri)
          }
        }
      })
      heat.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
      heat.setAttribute('val', new THREE.Float32BufferAttribute(val, 1))
      heat.setIndex(idx)
      heat.computeBoundingSphere()
    }

    // A near plane well away from the eye keeps depth precise enough for floors a few cm apart.
    // A narrow lens, so the view reads close to a drawing.
    const camera = new THREE.PerspectiveCamera(20, 1, Math.max(1, reach * 0.05), reach * 40)
    camera.up.set(0, 0, 1)
    // Start in an isometric view of the building: 35.3 degrees up, looking 45 degrees across its
    // longest side (not across north), from the corner nearest the south-west, the whole building
    // in frame.
    let side = 0, sideLen = 0
    for (const m of masses) {
      const r = m.footprint[0] as unknown as number[][]
      for (let k = 0; k < r.length - 1; k++) {
        const L = Math.hypot(r[k + 1][0] - r[k][0], r[k + 1][1] - r[k][1])
        if (L > sideLen) { sideLen = L; side = Math.atan2(r[k + 1][1] - r[k][1], r[k + 1][0] - r[k][0]) }
      }
    }
    const southWest = -0.65 - Math.PI / 2
    let from = side + Math.PI / 4
    while (from - southWest > Math.PI / 4) from -= Math.PI / 2
    while (from - southWest <= -Math.PI / 4) from += Math.PI / 2
    const across = Math.max(...pts.map((p) => Math.hypot(p[0] - ox, p[1] - oy)), 10)
    let az = from + Math.PI / 2, el2 = Math.atan(1 / Math.SQRT2)
    let dist = (Math.hypot(across, topZ / 2) / Math.sin((camera.fov * Math.PI) / 360)) * 1.02
    const target = new THREE.Vector3(0, 0, topZ / 2)
    const render = () => {
      const c = Math.cos(el2)
      camera.position.set(target.x + dist * c * Math.sin(az), target.y - dist * c * Math.cos(az), target.z + dist * Math.sin(el2))
      camera.lookAt(target)
      renderer.render(scene, camera)
    }
    // Pan moves the target across the screen, by the distance the pointer moved at the target's depth.
    const pan = (dx: number, dy: number) => {
      const per = (2 * dist * Math.tan((camera.fov * Math.PI) / 360)) / (el.clientHeight || 1)
      const right = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 0)
      const up = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 1)
      target.addScaledVector(right, -dx * per).addScaledVector(up, dy * per)
    }
    const levelZ = new Map<number, number>()
    for (const r of rooms) levelZ.set(r.storey, Math.min(levelZ.get(r.storey) ?? Infinity, r.z))
    const highest = levels.length ? levels[levels.length - 1] : 0
    const cutTo = (storey: number) => {
      // Everything whose floor is above the chosen storey's floor is hidden, colours included.
      const all = storey >= highest
      const z = (levelZ.get(storey) ?? Infinity) + 0.5
      for (const [fz, parts] of storeyParts) parts.forEach((p) => { p.visible = all || fz <= z })
      heatMat.uniforms.cutZ.value = all ? 1e9 : z + 1
      render()
    }
    api.current = { paint: () => { build(); render() }, cut: cutTo }
    const size = () => {
      const w = el.clientWidth || 1, h = el.clientHeight || 1
      renderer.setSize(w, h)
      camera.aspect = w / h; camera.updateProjectionMatrix(); render()
    }
    build()
    const ro = new ResizeObserver(size); ro.observe(el); size()
    let drag: { x: number; y: number; pan: boolean } | null = null
    const ray = new THREE.Raycaster()
    const down = (e: PointerEvent) => {
      e.preventDefault()
      drag = { x: e.clientX, y: e.clientY, pan: e.button === 1 || e.shiftKey }
      renderer.domElement.setPointerCapture(e.pointerId)
    }
    const up = () => { drag = null }
    const move = (e: PointerEvent) => {
      if (drag) {
        const dx = e.clientX - drag.x, dy = e.clientY - drag.y
        if (drag.pan) pan(dx, dy)
        else {
          az -= dx * 0.006
          el2 = Math.max(0.03, Math.min(1.5, el2 + dy * 0.006))
        }
        drag = { ...drag, x: e.clientX, y: e.clientY }
        render(); setHover(null); return
      }
      const b = renderer.domElement.getBoundingClientRect()
      ray.setFromCamera(new THREE.Vector2(((e.clientX - b.left) / b.width) * 2 - 1, -((e.clientY - b.top) / b.height) * 2 + 1), camera)
      const hit = ray.intersectObject(heatMesh).find((h) => h.point.z <= heatMat.uniforms.cutZ.value)
      if (hit && hit.faceIndex != null) {
        const r = rooms[faceRoom[hit.faceIndex]]
        setHover({ x: e.clientX - b.left, y: e.clientY - b.top, text: `Storey ${r.storey}, ${r.facing} wall. ${scaleRef.current.label(r)}` })
      } else setHover(null)
    }
    const wheel = (e: WheelEvent) => { e.preventDefault(); dist = Math.max(reach * 0.6, Math.min(reach * 12, dist * Math.exp(e.deltaY * 0.001))); render() }
    const d = renderer.domElement
    const menu = (e: Event) => e.preventDefault()
    d.addEventListener('pointerdown', down); d.addEventListener('pointerup', up); d.addEventListener('pointermove', move)
    d.addEventListener('wheel', wheel, { passive: false }); d.addEventListener('contextmenu', menu)
    return () => {
      ro.disconnect(); api.current = null
      d.removeEventListener('pointerdown', down); d.removeEventListener('pointerup', up); d.removeEventListener('pointermove', move); d.removeEventListener('wheel', wheel); d.removeEventListener('contextmenu', menu)
      disposables.forEach((x) => x.dispose()); renderer.dispose(); d.remove()
    }
  }, [rooms, masses, local, levels, layout])

  useEffect(() => { api.current?.paint() }, [scale])
  useEffect(() => { api.current?.cut(shown) }, [shown, rooms, masses, local, levels, layout])
  return (
    <div className="rooms-view" ref={host} data-rooms={rooms.length}>
      {levels.length > 1 ? (
        <label className="rooms-cut">
          <span>Storeys {levels[0]} to {shown}</span>
          <input type="range" min={levels[0]} max={top} step={1} value={shown} aria-label="Cut at storey"
            onChange={(e) => setCut(Number(e.target.value))} />
        </label>
      ) : null}
      {hover ? <div className="rooms-tip" style={{ left: hover.x + 12, top: hover.y + 12 }}>{hover.text}</div> : null}
    </div>
  )
}

/** The stepped legend under the view: ten bands, the low and high values at the ends. */
export function BandLegend({ scale, unit }: { scale: RoomScale; unit: (v: number) => string }) {
  return (
    <div className="band-legend" data-legend>
      <div className="band-title">{scale.title}</div>
      <div className="band-bar">{BANDS.map((c) => <i key={c} style={{ background: c }} />)}</div>
      <div className="band-ends"><span>{unit(scale.lo)}</span><span>{unit(scale.hi)}</span></div>
    </div>
  )
}
