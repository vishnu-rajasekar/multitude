// Show an edit at once, before the server answers. The server plays the same edit and its answer
// replaces this one, so these sums only have to agree with backend/multitude/edits.py to within
// the 1 cm the viewport compares at. Verbs and booleans are not here: they wait for the server.
import type { Edit } from '../contract/types'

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
  // v1.0.1: a closed mesh when the mass is not a plan pushed straight up (contracts.SolidMesh).
  solid?: { vertices: [number, number, number][]; triangles: [number, number, number][] } | null
}

/** A curve kept in the model, as in Rhino (contracts.Curve). */
export type P3 = [number, number, number]
export interface VCurve {
  id: string
  points: P3[]
  closed: boolean
  circle?: [number, number, number, number] | null
  created_by?: string
}

export const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x))

const num = (p: Record<string, unknown>, k: string, d = 0) => (p[k] === undefined ? d : Number(p[k]))
let counter = 0
export const newEditId = () => `e-${Date.now().toString(36)}${(counter++).toString(36)}`

/** A plan change, applied to the outline and, for a solid, to every point of its mesh. A change
 * that turns plans over (a mirror) also turns the mesh's faces round, or it would be inside out. */
const mapRings = (m: VMass, f: (x: number, y: number) => [number, number], flips = false): VMass => ({
  ...m, footprint: m.footprint.map((r) => r.map(([x, y]) => f(x, y))),
  ...(m.solid ? { solid: {
    vertices: m.solid.vertices.map(([x, y, z]) => [...f(x, y), z] as [number, number, number]),
    triangles: flips ? m.solid.triangles.map(([a, b, c]) => [a, c, b] as [number, number, number]) : m.solid.triangles,
  } } : {}),
})

const lift = (m: VMass, dz: number): VMass => (m.solid && dz
  ? { ...m, solid: { ...m.solid, vertices: m.solid.vertices.map(([x, y, z]) => [x, y, z + dz] as [number, number, number]) } }
  : m)

export function ringArea(r: Ring): number {
  let a = 0
  for (let i = 0; i < r.length - 1; i++) a += r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1]
  return a / 2
}

export const planArea = (m: { footprint: Ring[] }) =>
  Math.abs(ringArea(m.footprint[0])) - m.footprint.slice(1).reduce((s, h) => s + Math.abs(ringArea(h)), 0)

/** Area centroid, holes included: where the server turns and scales a mass if not told otherwise. */
function centroid(m: VMass): [number, number] {
  let A = 0, cx = 0, cy = 0
  m.footprint.forEach((r, ri) => {
    let a = 0, x = 0, y = 0
    for (let i = 0; i < r.length - 1; i++) {
      const k = r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1]
      a += k; x += (r[i][0] + r[i + 1][0]) * k; y += (r[i][1] + r[i + 1][1]) * k
    }
    const s = (a > 0 ? 1 : -1) * (ri === 0 ? 1 : -1) // solid adds, holes take away
    A += s * a; cx += s * x; cy += s * y
  })
  return A ? [cx / (3 * A), cy / (3 * A)] : m.footprint[0][0]
}

export function pushWall(m: VMass, mx: number, my: number, nx: number, ny: number, d: number): VMass | null {
  const rings = clone(m.footprint)
  let best: { dist: number; ri: number; i: number; ex: number; ey: number } | null = null
  rings.forEach((r, ri) => {
    const solidCcw = ringArea(r) > 0 === (ri === 0)
    for (let i = 0; i < r.length - 1; i++) {
      const [ax, ay] = r[i], [bx, by] = r[i + 1]
      const L = Math.hypot(bx - ax, by - ay)
      if (L < 1e-6) continue
      const s = solidCcw ? 1 : -1
      const ex = (s * (by - ay)) / L, ey = (-s * (bx - ax)) / L
      if (ex * nx + ey * ny < 0.9) continue
      const dist = Math.hypot((ax + bx) / 2 - mx, (ay + by) / 2 - my)
      if (!best || dist < best.dist) best = { dist, ri, i, ex, ey }
    }
  })
  if (!best) return null
  const { ri, i, ex, ey } = best as { ri: number; i: number; ex: number; ey: number }
  const r = rings[ri]
  const n = r.length - 1
  const j = (i + 1) % n
  r[i] = [r[i][0] + ex * d, r[i][1] + ey * d]
  r[j] = [r[j][0] + ex * d, r[j][1] + ey * d]
  r[n] = [...r[0]] as [number, number]
  return { ...m, footprint: rings }
}

/** The masses after an edit, or null if only the server can work it out. */
export function applyLocal(masses: VMass[], e: Edit, ftf: number): VMass[] | null {
  const p = e.params as Record<string, unknown>
  const ids = new Set(e.targets ?? [])
  const each = (f: (m: VMass) => VMass) => masses.map((m) => (ids.has(m.id) ? f(m) : m))
  // New ids go with targets in the order given, as on the server, not in the order of the masses.
  // A target may be a curve, so each copy takes the name at its own target's place.
  const sources = () => (e.targets ?? []).flatMap((t, i) => masses.filter((m) => m.id === t).map((m) => [m, i] as const))
  switch (e.kind) {
    case 'add': {
      const floors = num(p, 'floors', 1)
      return [...masses, {
        id: String(p.mass_id ?? e.id), role: 'manual', footprint: p.footprint as Ring[], floors,
        height_m: floors * ftf, base_m: num(p, 'base_storeys') * ftf, locked: false, created_by: 'add',
      }]
    }
    case 'delete': return masses.filter((m) => !ids.has(m.id))
    case 'move': {
      const dx = num(p, 'dx'), dy = num(p, 'dy'), dk = num(p, 'dstoreys')
      return each((m) => ({ ...lift(mapRings(m, (x, y) => [x + dx, y + dy]), dk * ftf), base_m: Math.max(0, m.base_m + dk * ftf) }))
    }
    case 'copy': {
      const dx = num(p, 'dx'), dy = num(p, 'dy'), dk = num(p, 'dstoreys')
      const names = (p.new_ids as string[]) ?? []
      return [...masses, ...sources().map(([m, i]) => ({
        ...lift(mapRings(m, (x, y) => [x + dx, y + dy]), dk * ftf), id: names[i] ?? `${e.id}.${i}`,
        base_m: Math.max(0, m.base_m + dk * ftf), locked: false, created_by: 'copy',
      }))]
    }
    case 'rotate': {
      const a = (num(p, 'angle') * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a)
      return each((m) => {
        const [ox, oy] = p.ox === undefined ? centroid(m) : [num(p, 'ox'), num(p, 'oy')]
        return mapRings(m, (x, y) => [ox + (x - ox) * c - (y - oy) * s, oy + (x - ox) * s + (y - oy) * c])
      })
    }
    case 'scale': {
      const a = (num(p, 'angle') * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a)
      const fu = num(p, 'fu', 1), fv = num(p, 'fv', 1)
      return each((m) => {
        const [ox, oy] = p.ox === undefined ? centroid(m) : [num(p, 'ox'), num(p, 'oy')]
        return mapRings(m, (x, y) => {
          const dx = x - ox, dy = y - oy
          const u = (dx * c + dy * s) * fu, v = (-dx * s + dy * c) * fv
          return [ox + u * c - v * s, oy + u * s + v * c]
        })
      })
    }
    case 'mirror': {
      const ax = num(p, 'ax'), ay = num(p, 'ay'), bx = num(p, 'bx'), by = num(p, 'by')
      const L = Math.hypot(bx - ax, by - ay) || 1
      const ux = (bx - ax) / L, uy = (by - ay) / L
      const flip = (x: number, y: number): [number, number] => {
        const dx = x - ax, dy = y - ay, t = dx * ux + dy * uy
        return [ax + 2 * t * ux - dx, ay + 2 * t * uy - dy]
      }
      if (p.copy) {
        const names = (p.new_ids as string[]) ?? []
        return [...masses, ...sources().map(([m, i]) => ({ ...mapRings(m, flip, true), id: names[i] ?? `${e.id}.${i}`, locked: false, created_by: 'mirror' }))]
      }
      return each((m) => mapRings(m, flip, true))
    }
    case 'storeys': case 'wall': case 'outline':
      if (masses.some((m) => ids.has(m.id) && m.solid)) return null
      if (e.kind === 'wall') return each((m) => pushWall(m, num(p, 'mx'), num(p, 'my'), num(p, 'nx'), num(p, 'ny'), num(p, 'distance')) ?? m)
      if (e.kind === 'outline') return each((m) => ({ ...m, footprint: p.footprint as Ring[] }))
      return each((m) => {
        const n = Math.max(1, p.floors !== undefined ? num(p, 'floors') : m.floors + num(p, 'delta'))
        return { ...m, floors: n, height_m: n * ftf }
      })
    default:
      return null
  }
}

const curveCentre = (c: VCurve): [number, number] => {
  if (c.circle) return [c.circle[0], c.circle[1]]
  const xs = c.points.map((q) => q[0]), ys = c.points.map((q) => q[1])
  return [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2]
}

const mapCurve = (c: VCurve, f: (x: number, y: number, z: number) => P3, keepCircle: boolean): VCurve => {
  let circle: VCurve['circle'] = null
  if (c.circle && keepCircle) { const q = f(c.circle[0], c.circle[1], c.circle[2]); circle = [q[0], q[1], q[2], c.circle[3]] }
  return { ...c, points: c.points.map(([x, y, z]) => f(x, y, z)), circle }
}

/** The curves after an edit, as backend/multitude/curves.py works them out. */
export function applyLocalCurves(curves: VCurve[], e: Edit, ftf: number): VCurve[] | null {
  const p = e.params as Record<string, unknown>
  const targets = e.targets ?? []
  const ids = new Set(targets)
  const each = (f: (c: VCurve) => VCurve) => curves.map((c) => (ids.has(c.id) ? f(c) : c))
  const copies = (f: (c: VCurve) => VCurve, made: string) => {
    const names = (p.new_ids as string[]) ?? []
    return [...curves, ...targets.flatMap((t, i) => curves.filter((c) => c.id === t)
      .map((c) => ({ ...f(c), id: names[i] ?? `${e.id}.${i}`, created_by: made })))]
  }
  switch (e.kind) {
    case 'curve': {
      let pts = (p.points as P3[]).map((q) => [Number(q[0]), Number(q[1]), Number(q[2])] as P3)
      const closed = !!p.closed
      if (closed && pts.length > 1 && pts[0].every((v, k) => v === pts.at(-1)![k])) pts = pts.slice(0, -1)
      const circle = p.circle ? (p.circle as number[]).map(Number) as [number, number, number, number] : null
      return [...curves, { id: String(p.curve_id ?? e.id), points: pts, closed, circle, created_by: 'curve' }]
    }
    case 'extrude': return p.delete_input ? curves.filter((c) => !ids.has(c.id)) : curves
    case 'delete': return curves.filter((c) => !ids.has(c.id))
    case 'move': case 'copy': {
      const dx = num(p, 'dx'), dy = num(p, 'dy'), dz = num(p, 'dstoreys') * ftf
      const f = (c: VCurve) => mapCurve(c, (x, y, z) => [x + dx, y + dy, z + dz], true)
      return e.kind === 'copy' ? copies(f, 'copy') : each(f)
    }
    case 'rotate': {
      const a = (num(p, 'angle') * Math.PI) / 180, co = Math.cos(a), si = Math.sin(a)
      return each((c) => {
        const [ox, oy] = p.ox === undefined ? curveCentre(c) : [num(p, 'ox'), num(p, 'oy')]
        return mapCurve(c, (x, y, z) => [ox + (x - ox) * co - (y - oy) * si, oy + (x - ox) * si + (y - oy) * co, z], true)
      })
    }
    case 'scale': {
      const a = (num(p, 'angle') * Math.PI) / 180, co = Math.cos(a), si = Math.sin(a)
      const fu = num(p, 'fu', 1), fv = num(p, 'fv', 1)
      return each((c) => {
        const [ox, oy] = p.ox === undefined ? curveCentre(c) : [num(p, 'ox'), num(p, 'oy')]
        const out = mapCurve(c, (x, y, z) => {
          const dx = x - ox, dy = y - oy
          const u = (dx * co + dy * si) * fu, v = (-dx * si + dy * co) * fv
          return [ox + u * co - v * si, oy + u * si + v * co, z]
        }, Math.abs(fu - fv) < 1e-12)
        if (out.circle && c.circle) out.circle = [out.circle[0], out.circle[1], out.circle[2], c.circle[3] * fu]
        return out
      })
    }
    case 'mirror': {
      const ax = num(p, 'ax'), ay = num(p, 'ay'), bx = num(p, 'bx'), by = num(p, 'by')
      const L = Math.hypot(bx - ax, by - ay) || 1
      const ux = (bx - ax) / L, uy = (by - ay) / L
      const f = (c: VCurve) => {
        const out = mapCurve(c, (x, y, z) => { const dx = x - ax, dy = y - ay, t = dx * ux + dy * uy; return [ax + 2 * t * ux - dx, ay + 2 * t * uy - dy, z] }, true)
        return c.closed ? { ...out, points: [...out.points].reverse() } : out
      }
      return p.copy ? copies(f, 'mirror') : each(f)
    }
    default: return curves
  }
}

/** Masses from curves for ExtrudeCrv, as the server makes them; null if any would be refused. */
function extrudeLocal(curves: VCurve[], e: Edit, ftf: number): VMass[] | null {
  const p = e.params as Record<string, unknown>
  const names = (p.new_ids as string[]) ?? []
  const floors = num(p, 'floors', 1)
  const out: VMass[] = []
  for (const [i, t] of (e.targets ?? []).entries()) {
    const c = curves.find((k) => k.id === t)
    if (!c) continue
    const z = c.points[0][2]
    if (!c.closed || floors < 1 || c.points.some((q) => Math.abs(q[2] - z) > 1e-6)) return null
    const ring: Ring = [...c.points.map((q) => [q[0], q[1]] as [number, number]), [c.points[0][0], c.points[0][1]]]
    out.push({ id: names[i] ?? `${e.id}.${i}`, role: 'manual', footprint: [ringArea(ring) < 0 ? ring.reverse() : ring],
      base_m: Math.max(0, z), floors, height_m: floors * ftf, locked: false, created_by: 'extrude' })
  }
  return out
}

/** Masses and curves after an edit, or null if only the server can work it out. */
export function applyLocalModel(masses: VMass[], curves: VCurve[], e: Edit, ftf: number): { masses: VMass[]; curves: VCurve[] } | null {
  const cs = applyLocalCurves(curves, e, ftf)
  if (!cs) return null
  if (e.kind === 'curve') return { masses, curves: cs }
  if (e.kind === 'extrude') {
    const made = extrudeLocal(curves, e, ftf)
    return made ? { masses: [...masses, ...made], curves: cs } : null
  }
  const ms = applyLocal(masses, e, ftf)
  return ms ? { masses: ms, curves: cs } : null
}
