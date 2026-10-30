// Use case: what do you want to build. Pick a target floor area under the zoning maximum and the
// few programme values the design rules read.
import type { Brief, Declared } from '../contract/types'
import { fmt } from '../format'
import type { Study } from '../study'
import { SidePanel } from '../ui'
import { Empty } from './RulesPage'

function Num({ label, d, step, onChange }: { label: string; d: Declared; step: number; onChange: (d: Declared) => void }) {
  return (
    <label className="field2">
      <span>{label}</span>
      <input type="number" step={step} value={d.value ?? ''} placeholder="not set"
        onChange={(e) => onChange({ ...d, value: e.target.value === '' ? null : Number(e.target.value), source: 'Designer input' })} />
      <small>{d.unit}</small>
      <em title={d.source}>{d.source}</em>
    </label>
  )
}

export function BriefPage({ s }: { s: Study }) {
  const b = s.brief
  const za = s.zoning?.analysis
  if (!s.site || !b || !za) return <Empty go={() => s.go('site')} />
  const max = za.max_floor_area_m2 ?? 0
  const target = b.target_floor_area_m2.value
  const set = (k: keyof Brief) => (d: Declared) => s.setBrief({ ...b, [k]: d })
  const setTarget = (v: number) => s.setBrief({ ...b, target_floor_area_m2: { value: v, unit: 'm2', source: 'Designer target, under the zoning maximum', verified: false } })
  const n2g = b.net_to_gross.value ?? 0.8
  const avg = b.avg_unit_gia_m2.value
  const homes = target && avg ? Math.floor((target * n2g) / avg) : null
  const hmax = Math.max(0, ...za.envelope.map((t) => t.top_m))
  const storeys = Math.max(1, Math.floor(hmax / b.floor_to_floor_m))
  const footprint = target ? target / storeys : null
  const option = s.view?.runs.metrics?.metrics.find((m) => m.key === 'gfa')?.value ?? null
  const dirty = JSON.stringify(b) !== s.savedBrief
  const W = 640
  const x = (v: number) => (max ? (v / max) * W : 0)

  return (
    <div className="page">
      <div className="canvas plain">
        <div className="capacity">
          <h2>Floor area on this lot</h2>
          <svg viewBox={`-10 -40 ${W + 20} 120`} width="100%" role="img" aria-label="Target floor area against the zoning maximum">
            <rect x={0} y={0} width={W} height={28} fill="var(--hover)" stroke="var(--zoning)" />
            {target ? <rect x={0} y={0} width={Math.min(W, x(target))} height={28} fill="var(--zoning)" opacity={0.85} /> : null}
            {option !== null ? <line x1={x(option)} x2={x(option)} y1={-8} y2={36} stroke="var(--accent)" strokeWidth={2} /> : null}
            <text x={0} y={-12}>0</text>
            <text x={W} y={-12} textAnchor="end">zoning maximum {fmt(max, 'm2')}</text>
            {target ? <text x={Math.min(W, x(target))} y={54} textAnchor="middle">target {fmt(target, 'm2')}</text> : null}
            {option !== null ? <text x={x(option)} y={72} textAnchor="middle" fill="var(--accent)">current option {fmt(option, 'm2')}</text> : null}
          </svg>
          <input className="target" type="range" min={0} max={Math.round(max)} step={50} value={target ?? 0}
            onChange={(e) => setTarget(Number(e.target.value))} aria-label="Target floor area" />
          <div className="headline">
            <div><small>Target</small><b>{fmt(target, 'm2')}</b><small>{max && target ? `${Math.round((target / max) * 100)}% of maximum` : 'drag to set'}</small></div>
            <div><small>Homes, about</small><b>{homes ?? '–'}</b><small>at {avg ?? '?'} m² average, {Math.round(n2g * 100)}% net</small></div>
            <div><small>Footprint if built to {storeys} storeys</small><b>{fmt(footprint, 'm2')}</b><small>{footprint ? `${Math.round((footprint / za.lot_area_m2) * 100)}% of the lot` : ''}</small></div>
          </div>
        </div>
      </div>
      <SidePanel id="brief" label="brief">
        <h1>What you want</h1>
        <p className="lead">These values drive the design rules and checks. Each keeps a note of where it came from.</p>
        <Num label="Average home" d={b.avg_unit_gia_m2} step={5} onChange={set('avg_unit_gia_m2')} />
        <Num label="Net to gross" d={b.net_to_gross} step={0.01} onChange={set('net_to_gross')} />
        <label className="field2">
          <span>Floor to floor</span>
          <input type="number" step={0.1} value={b.floor_to_floor_m} onChange={(e) => s.setBrief({ ...b, floor_to_floor_m: Number(e.target.value) })} />
          <small>m</small><em>Designer input</em>
        </label>
        <Num label="Max plan depth" d={b.max_floorplate_depth_m} step={0.5} onChange={set('max_floorplate_depth_m')} />
        <Num label="Min court width" d={b.min_court_width_m} step={1} onChange={set('min_court_width_m')} />
        <Num label="FAR cap" d={b.planning_far_cap} step={0.01} onChange={set('planning_far_cap')} />
        <Num label="Height limit" d={b.max_height_m} step={0.5} onChange={set('max_height_m')} />
        <div className="actions">
          <button type="button" className="primary" disabled={!dirty || !!s.busy} onClick={() => s.applyBrief()}>Save brief</button>
          <button type="button" disabled={dirty || !!s.busy} title={dirty ? 'Save the brief first' : ''}
            onClick={async () => { await s.fillEnvelope(); s.go('design') }}>Fill the envelope to this target →</button>
          <button type="button" onClick={() => s.go('design')}>Design →</button>
        </div>
        {s.briefRefresh?.length ? (
          <p className="note">{s.briefRefresh.map((r) => `${r.option_id}: ${Object.keys(r.rerun).join(', ') || 'nothing'} rerun`).join(' · ')}</p>
        ) : null}
      </SidePanel>
    </div>
  )
}
