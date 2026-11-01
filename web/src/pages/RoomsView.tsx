// The massing with its assumed rooms coloured on the walls: one look shows which walls are dark or
// overheat. Drag to turn, wheel to zoom. Point at a room to read it; the table beside it holds the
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
    const ctxMat = new THREE.MeshLambertMaterial({ color: dark ? 0x26262c : 0xe6e6ea, transparent: true, opacity: 0.75 })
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
    // One thin coloured panel per room, standing just off the wall.
    const n = rooms.length
    const pos = new Float32Array(n * 18), col = new Float32Array(n * 18)
    rooms.forEach((r, i) => {
      const hw = Math.max(1.4, (r.wall_m2 / 3.0) / 2 - 0.15)
      const hh = 1.3
      const cx = r.x - ox + r.nx * 0.15, cy = r.y - oy + r.ny * 0.15, cz = r.z + 1.5
      const c = [[-hw, -hh], [hw, -hh], [hw, hh], [-hw, -hh], [hw, hh], [-hw, hh]]
      c.forEach(([s, h], k) => { pos.set([cx + r.dx * s, cy + r.dy * s, cz + h], (i * 6 + k) * 3) })
    })
    const panels = new THREE.BufferGeometry()
    panels.setAttribute('position', new THREE.BufferAttribute(pos, 3))
    panels.setAttribute('color', new THREE.BufferAttribute(col, 3))
    const panelMat = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide })
    const panelMesh = new THREE.Mesh(panels, panelMat)
    scene.add(panelMesh)
    disposables.push(panels, panelMat)

    const camera = new THREE.PerspectiveCamera(32, 1, 0.5, reach * 40)
    camera.up.set(0, 0, 1)
    let az = -0.65, el2 = 0.5, dist = reach * 3.4
    const render = () => {
      const c = Math.cos(el2)
      camera.position.set(dist * c * Math.sin(az), -dist * c * Math.cos(az), top / 2 + dist * Math.sin(el2))
      camera.lookAt(0, 0, top / 2)
      renderer.render(scene, camera)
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
    let drag: { x: number; y: number } | null = null
    const ray = new THREE.Raycaster()
    const down = (e: PointerEvent) => { drag = { x: e.clientX, y: e.clientY }; renderer.domElement.setPointerCapture(e.pointerId) }
    const up = () => { drag = null }
    const move = (e: PointerEvent) => {
      if (drag) {
        az -= (e.clientX - drag.x) * 0.006
        el2 = Math.max(0.03, Math.min(1.5, el2 + (e.clientY - drag.y) * 0.006))
        drag = { x: e.clientX, y: e.clientY }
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
    d.addEventListener('pointerdown', down); d.addEventListener('pointerup', up); d.addEventListener('pointermove', move)
    d.addEventListener('wheel', wheel, { passive: false })
    return () => {
      ro.disconnect(); api.current = null
      d.removeEventListener('pointerdown', down); d.removeEventListener('pointerup', up); d.removeEventListener('pointermove', move); d.removeEventListener('wheel', wheel)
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
