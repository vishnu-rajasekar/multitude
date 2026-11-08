// Windows for the room study: a layout and how much of the wall is glass (WWR), for the whole
// building or facing by facing. Saved in the brief, so every option is studied with the same windows;
// a change reruns daylight, energy and comfort. Ranges follow windows.py: each layout holds 15% up to
// what fits in the assumed room.
import { useEffect, useState } from 'react'
import type { Brief, Glazing } from '../contract/types'
import { Seg } from '../ui'
import { type Layout, MAX_WWR, MIN_WWR, ROOM_W, STOREY, windowRects } from '../windows'

type Facing = 'N' | 'E' | 'S' | 'W'
const LAYOUTS: [Layout, string][] = [['punched', 'Punched'], ['ribbon', 'Ribbon'], ['floor_to_ceiling', 'Floor to ceiling'], ['paired', 'Paired']]
const MAX = MAX_WWR
const MIN = MIN_WWR
const FACINGS: Facing[] = ['N', 'E', 'S', 'W']
const DEFAULT: Glazing = { layout: 'punched', wwr: 0.4, wwr_by_facing: {} }
const pct = (v: number) => `${Math.round(v * 100)}%`

/** A small elevation of three rooms' wall with their windows, so the layout reads at a glance. */
function Elevation({ layout, wwr }: { layout: Layout; wwr: number }) {
  const W = ROOM_W, H = STOREY
  const rects = windowRects(layout, wwr)
  const k = 14
  return (
    <svg className="glazing-elev" viewBox={`0 0 ${W * k * 3} ${H * k}`} aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <g key={i} transform={`translate(${i * W * k} 0)`}>
          <rect x={0} y={0} width={W * k} height={H * k} className="wall" />
          {rects.map(([s0, s1, z0, z1], j) => <rect key={j} x={s0 * k} y={(H - z1) * k} width={(s1 - s0) * k} height={(z1 - z0) * k} className="glass" />)}
        </g>
      ))}
    </svg>
  )
}

export function GlazingPanel({ brief, busy, apply }: { brief: Brief; busy: boolean; apply: (b: Brief) => void }) {
  const saved = brief.glazing ?? DEFAULT
  const [g, setG] = useState<Glazing>(saved)
  useEffect(() => { setG(brief.glazing ?? DEFAULT) }, [brief.glazing])
  const top = MAX[g.layout]
  const byFacing = Object.keys(g.wwr_by_facing ?? {}).length > 0
  const commit = (next: Glazing) => {
    // Keep every ratio inside what the layout can hold.
    const cap = (v: number) => Math.min(MAX[next.layout], Math.max(MIN, v))
    const clean: Glazing = { ...next, wwr: cap(next.wwr), wwr_by_facing: Object.fromEntries(Object.entries(next.wwr_by_facing ?? {}).map(([f, v]) => [f, cap(v as number)])) }
    setG(clean)
    if (JSON.stringify(clean) !== JSON.stringify(saved)) apply({ ...brief, glazing: clean })
  }
  const slider = (label: string, value: number, set: (v: number) => Glazing) => (
    <label className="glazing-row" key={label}>
      <span>{label}</span>
      <input type="range" min={MIN} max={top} step={0.01} value={value} disabled={busy} aria-label={`Wall-to-window ratio ${label}`}
        onChange={(e) => setG(set(Number(e.target.value)))}
        onPointerUp={(e) => commit(set(Number((e.target as HTMLInputElement).value)))}
        onKeyUp={(e) => commit(set(Number((e.target as HTMLInputElement).value)))} />
      <b>{pct(value)}</b>
    </label>
  )
  return (
    <div className="glazing" data-glazing>
      <h2>Windows</h2>
      <Seg value={g.layout} options={LAYOUTS} onChange={(layout) => commit({ ...g, layout })} />
      <Elevation layout={g.layout} wwr={g.wwr} />
      {byFacing
        ? FACINGS.map((f) => slider(f, g.wwr_by_facing?.[f] ?? g.wwr, (v) => ({ ...g, wwr_by_facing: { ...(g.wwr_by_facing ?? {}), [f]: v } })))
        : slider('All', g.wwr, (v) => ({ ...g, wwr: v }))}
      <label className="glazing-check">
        <input type="checkbox" checked={byFacing} disabled={busy}
          onChange={(e) => commit(e.target.checked ? { ...g, wwr_by_facing: Object.fromEntries(FACINGS.map((f) => [f, g.wwr])) } : { ...g, wwr_by_facing: {} })} />
        Set each facing (N, E, S, W)
      </label>
      <p className="note">Wall-to-window ratio: glass opening over the wall, one storey high. Every option is studied with these windows.</p>
    </div>
  )
}
