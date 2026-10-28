// Hand over an option as a file, written in the browser: .3dm for Rhino (rhino3dm.js, MIT) and
// .glb for any 3D viewer (three.js GLTFExporter). Both use local metres, Z up in .3dm; the .glb
// is turned to Y up as glTF expects. rhino3dm and its WebAssembly load only when exporting.
import * as THREE from 'three'
import { GLTFExporter } from 'three/examples/jsm/exporters/GLTFExporter.js'
import type { LocalSite } from '../api'
import type { Mass } from '../contract/types'
import { prism, type Ring } from './engine'

export interface Handover {
  optionId: string
  masses: Mass[]
  local: LocalSite
  origin: { x: number; y: number }
  crs: string
}

function save(data: BlobPart, name: string, type: string) {
  const url = URL.createObjectURL(new Blob([data], { type }))
  const a = document.createElement('a')
  a.href = url; a.download = name; a.click()
  URL.revokeObjectURL(url)
}

const ccw = (r: Ring): Ring => {
  let a = 0
  for (let i = 0; i < r.length - 1; i++) a += r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1]
  return a >= 0 ? r : [...r].reverse()
}

export async function exportGlb(h: Handover) {
  const scene = new THREE.Scene()
  const root = new THREE.Group()
  root.rotation.x = -Math.PI / 2 // Z up (ours) to Y up (glTF)
  scene.add(root)
  const massMat = new THREE.MeshStandardMaterial({ color: 0xf0f0f0 })
  const ctxMat = new THREE.MeshStandardMaterial({ color: 0xbdbdbd })
  for (const m of h.masses) {
    const mesh = new THREE.Mesh(prism(m.footprint as Ring[], m.base_m, m.height_m), massMat)
    mesh.name = m.id
    mesh.userData = { floors: m.floors, height_m: m.height_m, base_m: m.base_m, locked: m.locked }
    root.add(mesh)
  }
  for (const [i, c] of h.local.context.entries()) {
    const mesh = new THREE.Mesh(prism(c.footprint as Ring[], 0, c.height_m ?? 3), ctxMat)
    mesh.name = `context.${i}`
    root.add(mesh)
  }
  scene.userData = { option: h.optionId, units: 'm', crs: h.crs, local_origin: h.origin }
  const out = await new GLTFExporter().parseAsync(scene, { binary: true })
  save(out as ArrayBuffer, `${h.optionId}.glb`, 'model/gltf-binary')
}

export async function export3dm(h: Handover) {
  const [{ default: init }, { default: wasmUrl }] = await Promise.all([
    import('rhino3dm/rhino3dm.module.js'), import('rhino3dm/rhino3dm.wasm?url'),
  ])
  const rhino = await init({ locateFile: () => wasmUrl } as never)
  const doc = new rhino.File3dm()
  doc.settings().modelUnitSystem = rhino.UnitSystem.Meters
  doc.applicationName = 'Multitude'
  doc.strings().set('multitude_option', h.optionId)
  doc.strings().set('multitude_crs', h.crs)
  doc.strings().set('multitude_local_origin', `${h.origin.x},${h.origin.y}`)
  const layer = (name: string, rgb: [number, number, number]) =>
    doc.layers().addLayer(name, { r: rgb[0], g: rgb[1], b: rgb[2], a: 255 })
  const L = {
    mass: layer('Multitude Masses', [40, 40, 40]),
    locked: layer('Multitude Locked', [110, 110, 110]),
    ctx: layer('Multitude Context', [170, 170, 170]),
    site: layer('Multitude Site', [0, 0, 0]),
  }
  const attrs = (layerIndex: number, name: string) => {
    const a = new rhino.ObjectAttributes()
    a.layerIndex = layerIndex
    a.name = name
    return a
  }
  const add = (rings: Ring[], base: number, height: number, a: InstanceType<typeof rhino.ObjectAttributes>) => {
    if (rings.length === 1) {
      // A closed extrusion: Rhino sees a proper solid it can edit.
      const pts = ccw(rings[0]).map(([x, y]) => [x, y, base])
      const ext = rhino.Extrusion.create(new rhino.PolylineCurve(pts), height, true)
      if (ext) { doc.objects().addExtrusion(ext, a); return }
    }
    // Plans with holes (a court): a closed mesh with the holes.
    const g = prism(rings, base, height)
    const bg = new THREE.BufferGeometry()
    bg.setAttribute('position', g.getAttribute('position'))
    if (g.getIndex()) bg.setIndex(g.getIndex())
    doc.objects().addMesh(rhino.Mesh.createFromThreejsJSON(bg.toJSON()), a)
  }
  for (const m of h.masses) {
    const a = attrs(m.locked ? L.locked : L.mass, m.id)
    a.setUserString('floors', String(m.floors))
    a.setUserString('height_m', String(m.height_m))
    a.setUserString('base_m', String(m.base_m))
    a.setUserString('option', h.optionId)
    add(m.footprint as Ring[], m.base_m, m.height_m, a)
  }
  for (const [i, c] of h.local.context.entries()) add(c.footprint as Ring[], 0, c.height_m ?? 3, attrs(L.ctx, `context.${i}`))
  for (const r of h.local.site) doc.objects().addPolyline(r.map(([x, y]) => [x, y, 0]), attrs(L.site, 'site'))
  save(doc.toByteArray() as Uint8Array<ArrayBuffer>, `${h.optionId}.3dm`, 'application/octet-stream')
}
