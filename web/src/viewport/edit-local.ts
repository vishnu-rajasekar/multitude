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
}

export const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x))

const num = (p: Record<string, unknown>, k: string, d = 0) => (p[k] === undefined ? d : Number(p[k]))
let counter = 0
export const newEditId = () => `e-${Date.now().toString(36)}${(counter++).toString(36)}`

const mapRings = (m: VMass, f: (x: number, y: number) => [number, number]): VMass => ({
  ...m, footprint: m.footprint.map((r) => r.map(([x, y]) => f(x, y))),
})

export function ringArea(r: Ring): number {
  let a = 0
  for (let i = 0; i < r.length - 1; i++) a += r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1]
  return a / 2
}

export const planArea = (m: { footprint: Ring[] }) =>
  Math.abs(ringArea(m.footprint[0])) - m.footprint.slice(1).reduce((s, h) => s + Math.abs(ringArea(h)), 0)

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
      return each((m) => ({ ...mapRings(m, (x, y) => [x + dx, y + dy]), base_m: Math.max(0, m.base_m + dk * ftf) }))
    }
    case 'copy': {
      const dx = num(p, 'dx'), dy = num(p, 'dy'), dk = num(p, 'dstoreys')
      const names = (p.new_ids as string[]) ?? []
      const src = masses.filter((m) => ids.has(m.id))
      return [...masses, ...src.map((m, i) => ({
        ...mapRings(m, (x, y) => [x + dx, y + dy]), id: names[i] ?? `${e.id}.${i}`,
        base_m: Math.max(0, m.base_m + dk * ftf), locked: false, created_by: 'copy',
      }))]
    }
    case 'rotate': {
      const a = (num(p, 'angle') * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a)
      const ox = num(p, 'ox'), oy = num(p, 'oy')
      return each((m) => mapRings(m, (x, y) => [ox + (x - ox) * c - (y - oy) * s, oy + (x - ox) * s + (y - oy) * c]))
    }
    case 'scale': {
      const a = (num(p, 'angle') * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a)
      const ox = num(p, 'ox'), oy = num(p, 'oy'), fu = num(p, 'fu', 1), fv = num(p, 'fv', 1)
      return each((m) => mapRings(m, (x, y) => {
        const dx = x - ox, dy = y - oy
        const u = (dx * c + dy * s) * fu, v = (-dx * s + dy * c) * fv
        return [ox + u * c - v * s, oy + u * s + v * c]
      }))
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
        const src = masses.filter((m) => ids.has(m.id))
        return [...masses, ...src.map((m, i) => ({ ...mapRings(m, flip), id: names[i] ?? `${e.id}.${i}`, locked: false, created_by: 'mirror' }))]
      }
      return each((m) => mapRings(m, flip))
    }
    case 'storeys':
      return each((m) => {
        const n = Math.max(1, p.floors !== undefined ? num(p, 'floors') : m.floors + num(p, 'delta'))
        return { ...m, floors: n, height_m: n * ftf }
      })
    case 'wall':
      return each((m) => pushWall(m, num(p, 'mx'), num(p, 'my'), num(p, 'nx'), num(p, 'ny'), num(p, 'distance')) ?? m)
    case 'outline':
      return each((m) => ({ ...m, footprint: p.footprint as Ring[] }))
    default:
      return null
  }
}
