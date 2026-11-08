// The massing with its assumed rooms coloured on the walls: one look shows which walls are dark or
// overheat. Navigation as in the Design viewport (Rhino): right-drag or drag to turn, Shift+right-drag
// or middle-drag to pan, wheel to zoom. Point at a room to read it; the table beside it holds the
// same numbers, so nothing depends on colour or hover alone.
import { useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import type { LocalSite, RoomResult } from '../api'
import type { Mass } from '../contract/types'

export interface RoomScale { value: (r: RoomResult) => number; lo: number; hi: number; ramp: 'blue' | 'orange'; label: (r: RoomResult) => string }

const RAMPS: Record<RoomScale['ramp'], number[][]> = {
  blue: [[205, 226, 251], [134, 182, 239], [57, 135, 229], [28, 92, 171], [13, 54, 107]],
  orange: [[252, 226, 208], [245, 178, 140], [235, 104, 52], [176, 66, 24], [110, 38, 12]],
}
export const rampColour = (ramp: RoomScale['ramp'], f: number): [number, number, number] => {
  const s = RAMPS[ramp]
  const x = Math.max(0, Math.min(1, f)) * (s.length - 1)
  const i = Math.min(s.length - 2, Math.floor(x)); const t = x - i
  return s[i].map((v, k) => (v + (s[i + 1][k] - v) * t) / 255) as [number, number, number]
}

function prism(rings: number[][][], base: number, height: number, ox: number, oy: number): THREE.BufferGeometry {
  const shape = new THREE.Shape(rings[0].map(([x, y]) => new THREE.Vector2(x - ox, y - oy)))
  for (const h of rings.slice(1)) shape.holes.push(new THREE.Path(h.map(([x, y]) => new THREE.Vector2(x - ox, y - oy))))
  const g = new THREE.ExtrudeGeometry(shape, { depth: height, bevelEnabled: false })
  g.translate(0, 0, base)
  return g
}

export function RoomsView({ rooms, masses, local, scale }: { rooms: RoomResult[]; masses: Mass[]; local: LocalSite | null; scale: RoomScale }) {
  const host = useRef<HTMLDivElement>(null)
  const scaleRef = useRef(scale)
  scaleRef.current = scale
  const api = useRef<{ paint: () => void } | null>(null)
  const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null)

  useEffect(() => {
    const el = host.current
    if (!el || !masses.length) return
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true })
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio))
    el.appendChild(renderer.domElement)
    const scene = new THREE.Scene()
    const pts = masses.flatMap((m) => m.footprint[0] as unknown as number[][])
    const ox = pts.reduce((a, p) => a + p[0], 0) / pts.length
    const oy = pts.reduce((a, p) => a + p[1], 0) / pts.length
    const top = Math.max(...masses.map((m) => m.base_m + m.height_m))
    const reach = Math.max(...pts.map((p) => Math.hypot(p[0] - ox, p[1] - oy)), top, 20)
    const dark = document.documentElement.dataset.theme !== 'light'
    const massMat = new THREE.MeshLambertMaterial({ color: dark ? 0x4a4a52 : 0xd8d8dc })
    // Opaque: see-through neighbours sorted badly and looked patchy when turning.
    const ctxMat = new THREE.MeshLambertMaterial({ color: dark ? 0x2a2a30 : 0xe6e6ea })
    scene.add(new THREE.HemisphereLight(0xffffff, 0x777777, 2.4))
    const sun = new THREE.DirectionalLight(0xffffff, 1.2); sun.position.set(-0.5, -0.8, 1); scene.add(sun)
    const disposables: { dispose: () => void }[] = [massMat, ctxMat]
    for (const m of masses) {
      const g = prism(m.footprint as unknown as number[][][], m.base_m, m.height_m, ox, oy); disposables.push(g)
      scene.add(new THREE.Mesh(g, massMat))
    }
    for (const c of local?.context ?? []) {
      if (!c.footprint?.[0]?.length) continue
      if (!c.footprint[0].some((p) => Math.hypot(p[0] - ox, p[1] - oy) < 220)) continue
      const g = prism(c.footprint, 0, c.height_m ?? local?.unknown_height_m ?? 12, ox, oy); disposables.push(g)
      scene.add(new THREE.Mesh(g, ctxMat))
    }
    // One coloured panel per room, covering the share of wall the room stands for (its width along
    // the wall, one storey high), on the wall itself, so the colours tile the facade. A thin line
    // between panels keeps the rooms readable.
    const n = rooms.length
    const pos = new Float32Array(n * 18), col = new Float32Array(n * 18)
    const edge: number[] = []
    rooms.forEach((r, i) => {
      const h = r.h > 0 ? r.h : 3
      const hw = r.wall_m2 / h / 2
      const cx = r.x - ox + r.nx * 0.03, cy = r.y - oy + r.ny * 0.03
      const at = (s: number, z: number) => [cx + r.dx * s, cy + r.dy * s, r.z + z]
      const c = [[-hw, 0], [hw, 0], [hw, h], [-hw, 0], [hw, h], [-hw, h]]
      c.forEach(([s, z], k) => { pos.set(at(s, z), (i * 6 + k) * 3) })
      const q = [at(-hw, 0), at(hw, 0), at(hw, h), at(-hw, h)].map(([x, y, z]) => [x + r.nx * 0.02, y + r.ny * 0.02, z])
      for (let k = 0; k < 4; k++) edge.push(...q[k], ...q[(k + 1) % 4])
    })
    const panels = new THREE.BufferGeometry()
    panels.setAttribute('position', new THREE.BufferAttribute(pos, 3))
    panels.setAttribute('color', new THREE.BufferAttribute(col, 3))
    const panelMat = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 })
    const panelMesh = new THREE.Mesh(panels, panelMat)
    scene.add(panelMesh)
    const edges = new THREE.BufferGeometry()
    edges.setAttribute('position', new THREE.Float32BufferAttribute(edge, 3))
    const edgeMat = new THREE.LineBasicMaterial({ color: dark ? 0x1b1b20 : 0xffffff, transparent: true, opacity: 0.55 })
    scene.add(new THREE.LineSegments(edges, edgeMat))
    disposables.push(panels, panelMat, edges, edgeMat)

    const camera = new THREE.PerspectiveCamera(32, 1, 0.5, reach * 40)
    camera.up.set(0, 0, 1)
    let az = -0.65, el2 = 0.5, dist = reach * 3.4
    const target = new THREE.Vector3(0, 0, top / 2)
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
    const paint = () => {
      const s = scaleRef.current
      rooms.forEach((r, i) => {
        const [a, b, g] = rampColour(s.ramp, (s.value(r) - s.lo) / Math.max(1e-6, s.hi - s.lo))
        for (let k = 0; k < 6; k++) col.set([a, b, g], (i * 6 + k) * 3)
      })
      panels.attributes.color.needsUpdate = true
      render()
    }
    api.current = { paint }
    const size = () => {
      const w = el.clientWidth || 1, h = el.clientHeight || 1
      renderer.setSize(w, h)
      camera.aspect = w / h; camera.updateProjectionMatrix(); render()
    }
    const ro = new ResizeObserver(size); ro.observe(el); size(); paint()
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
      const hit = ray.intersectObject(panelMesh)[0]
      if (hit && hit.faceIndex != null) {
        const r = rooms[Math.floor(hit.faceIndex / 2)]
        setHover({ x: e.clientX - b.left, y: e.clientY - b.top, text: `Storey ${r.storey}, ${r.facing} wall. ${scaleRef.current.label(r)}` })
      } else setHover(null)
    }
    const wheel = (e: WheelEvent) => { e.preventDefault(); dist = Math.max(reach * 0.8, Math.min(reach * 12, dist * Math.exp(e.deltaY * 0.001))); render() }
    const d = renderer.domElement
    const menu = (e: Event) => e.preventDefault()
    d.addEventListener('pointerdown', down); d.addEventListener('pointerup', up); d.addEventListener('pointermove', move)
    d.addEventListener('wheel', wheel, { passive: false }); d.addEventListener('contextmenu', menu)
    return () => {
      ro.disconnect(); api.current = null
      d.removeEventListener('pointerdown', down); d.removeEventListener('pointerup', up); d.removeEventListener('pointermove', move); d.removeEventListener('wheel', wheel); d.removeEventListener('contextmenu', menu)
      disposables.forEach((x) => x.dispose()); renderer.dispose(); d.remove()
    }
  }, [rooms, masses, local])

  useEffect(() => { api.current?.paint() }, [scale])
  return (
    <div className="rooms-view" ref={host} data-rooms={rooms.length}>
      {hover ? <div className="rooms-tip" style={{ left: hover.x + 12, top: hover.y + 12 }}>{hover.text}</div> : null}
    </div>
  )
}
