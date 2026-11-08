// Window rectangles for a layout and wall-to-window ratio, in one room's wall coordinates: s along
// the wall from the room's left edge (0 to 3.6 m), z above its floor. The same rules as
// backend/multitude/windows.py, which the daylight tables were calculated with.
import type { Glazing } from './contract/types'

export type Layout = Glazing['layout']
export type Rect = [number, number, number, number]
export const ROOM_W = 3.6, STOREY = 3.0, CLEAR = 2.7, HEAD = 2.4, TALL = 1.65
export const MIN_WWR = 0.15
export const MAX_WWR: Record<Layout, number> = { punched: 0.8, ribbon: 0.9, floor_to_ceiling: 0.9, paired: 0.675 }

const band = (w: number, a: number): [number, number] => { const h = a / w; return h <= HEAD ? [HEAD - h, HEAD] : [0, Math.min(CLEAR, h)] }

export function windowRects(layout: Layout, wwr: number): Rect[] {
  const area = Math.min(MAX_WWR[layout], Math.max(MIN_WWR, wwr)) * ROOM_W * STOREY
  if (layout === 'ribbon') { const [z0, z1] = band(ROOM_W, area); return [[0, ROOM_W, z0, z1]] }
  if (layout === 'floor_to_ceiling') { const w = Math.min(ROOM_W, area / CLEAR); return [[(ROOM_W - w) / 2, (ROOM_W + w) / 2, 0, CLEAR]] }
  if (layout === 'punched') { const w = Math.min(ROOM_W - 0.4, area / TALL); const [z0, z1] = band(w, area); return [[(ROOM_W - w) / 2, (ROOM_W + w) / 2, z0, z1]] }
  const w = Math.min(ROOM_W / 2 - 0.45, area / 2 / TALL)
  const [z0, z1] = band(w, area / 2)
  return [ROOM_W / 4, (3 * ROOM_W) / 4].map((c) => [c - w / 2, c + w / 2, z0, z1])
}

/** The wall around the windows, as rectangles that do not overlap them (for drawing). */
export function wallPieces(wins: Rect[], width = ROOM_W, height = STOREY): Rect[] {
  const ss = [...new Set([0, width, ...wins.flatMap((w) => [w[0], w[1]])])].sort((a, b) => a - b)
  const zs = [...new Set([0, height, ...wins.flatMap((w) => [w[2], w[3]])])].sort((a, b) => a - b)
  const out: Rect[] = []
  for (let i = 0; i < ss.length - 1; i++) {
    for (let j = 0; j < zs.length - 1; j++) {
      const [a, b, c, d] = [ss[i], ss[i + 1], zs[j], zs[j + 1]]
      if (b - a < 1e-6 || d - c < 1e-6) continue
      if (!wins.some((w) => w[0] <= a + 1e-6 && b <= w[1] + 1e-6 && w[2] <= c + 1e-6 && d <= w[3] + 1e-6)) out.push([a, b, c, d])
    }
  }
  return out
}
