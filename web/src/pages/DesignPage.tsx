// Use case: shape options. The model in 3D, the recipe, locks, and a short verdict per option.
import type { DesignParams } from '../contract/types'
import { fmt, metric } from '../format'
import { MapView } from '../MapView'
import type { Study } from '../study'
import { CheckRow, Chip, Seg } from '../ui'
import { Empty } from './RulesPage'

type Side = NonNullable<DesignParams['passage_side']>
const SIDES: [Side | null, string][] = [[null, 'none'], ['N', 'N'], ['E', 'E'], ['S', 'S'], ['W', 'W']]

export function DesignPage({ s }: { s: Study }) {
  if (!s.site || !s.pid) return <Empty go={() => s.go('site')} />
  const p = s.params
  const set = <K extends keyof DesignParams>(k: K, v: DesignParams[K]) => s.setParams({ ...p, [k]: v })
  const v = s.view
  const m = v?.runs.metrics
  const checks = [...(m?.checks ?? []), ...(v?.runs.solar?.checks ?? [])]
  const fails = checks.filter((c) => c.assessment === 'fail')
  const develop = s.mode === 'develop' && v
  const pinned = !!v && s.compare.some((c) => c.option.id === v.option.id)

  return (
    <div className="page">
      <div className="canvas">
        <MapView context={s.site.context} siteBbl={s.site.site.bbl} masses={v?.geojson ?? null}
          envelope={s.zoning?.envelope_geojson} selectedMass={s.selectedMass} onSelectMass={s.setSelectedMass} />
        <div className="canvas-note">Grey: masses. Dark: locked. Blue: zoning envelope. Click a mass to select it.</div>
      </div>
      <aside className="panel">
        <h1>Shape options</h1>
        <div className="seg big">
          <button type="button" className={s.mode === 'explore' ? 'on' : ''} onClick={() => s.setMode('explore')}>New option</button>
          <button type="button" className={s.mode === 'develop' ? 'on' : ''} disabled={!v} onClick={() => s.setMode('develop')}>Develop this one</button>
        </div>

        <div className="recipe">
          <div className="row2"><span>Type</span>
            <Seg value={p.family ?? 'court'} options={[['court', 'court block'], ['bars', 'parallel bars']]} onChange={(x) => set('family', x)} /></div>
          <div className="row2"><span>Storeys</span>
            <input type="range" min={2} max={12} value={p.floors} onChange={(e) => set('floors', Number(e.target.value))} /><b>{p.floors}</b></div>
          <div className="row2"><span>Depth</span>
            <input type="range" min={8} max={16} step={0.5} value={p.depth_m} onChange={(e) => set('depth_m', Number(e.target.value))} /><b>{p.depth_m} m</b></div>
          <div className="row2"><span>Edge offset</span>
            <input type="range" min={0} max={6} step={0.5} value={p.edge_offset_m} onChange={(e) => set('edge_offset_m', Number(e.target.value))} /><b>{p.edge_offset_m} m</b></div>
          {p.family === 'court' ? (
            <>
              <div className="row2"><span>Passage</span><Seg value={p.passage_side ?? null} options={SIDES} onChange={(x) => set('passage_side', x)} /></div>
              <div className="row2"><span>Lower a side</span><Seg value={p.step_side ?? null} options={SIDES} onChange={(x) => set('step_side', x)} /></div>
              {p.step_side ? (
                <div className="row2"><span>by storeys</span>
                  <input type="range" min={1} max={Math.max(1, (p.floors ?? 2) - 1)} value={p.step_floors} onChange={(e) => set('step_floors', Number(e.target.value))} /><b>{p.step_floors}</b></div>
              ) : null}
            </>
          ) : (
            <>
              <div className="row2"><span>Bar direction</span>
                <Seg value={p.bar_axis ?? 'east_west'} options={[['east_west', 'E–W'], ['north_south', 'N–S'], ['site_long', 'along lot']]} onChange={(x) => set('bar_axis', x)} /></div>
              <div className="row2"><span>Link bars</span>
                <Seg value={p.connector ? 'y' : 'n'} options={[['n', 'no'], ['y', 'yes']]} onChange={(x) => set('connector', x === 'y')} /></div>
            </>
          )}
        </div>
        <div className="actions">
          <button type="button" className="primary" disabled={!!s.busy} onClick={() => s.generate()}>{develop ? 'Regenerate, keep locks' : 'Generate'}</button>
          <button type="button" disabled={!!s.busy} onClick={s.runExplore}>Explore 40</button>
        </div>

        {s.explore ? (
          <details className="more" open>
            <summary>{s.explore.counts.acceptable} of {s.explore.counts.sampled} variants pass · pick one</summary>
            {s.explore.shortlist.map((r) => (
              <button type="button" key={r.option_id} className="link-row" onClick={() => { s.setMode('explore'); s.generate(r.params, 'explore') }}>
                {r.signature.split('|').slice(0, 3).join(' ')} <span className="dim">FAR {fmt(r.far, 'ratio')} · {fmt(r.units_est, 'count')} homes</span>
              </button>
            ))}
          </details>
        ) : null}

        {v ? (
          <>
            <h2>{v.option.id} {v.option.generated ? null : <Chip state="fail" />}</h2>
            {!v.option.generated ? <p className="warn">Not generated: {v.option.trace.find((t) => !t.applied)?.reason}</p> : null}
            <div className="headline small">
              {(['gfa', 'far', 'units_est', 'max_height'] as const).map((k) => {
                const x = metric(m?.metrics, k)
                return <div key={k}><small>{x?.label ?? k}</small><b>{x ? fmt(x.value, x.unit, k) : '–'}</b></div>
              })}
            </div>
            <div className="verdict">
              {fails.length ? <span className="bad">{fails.length} check{fails.length > 1 ? 's' : ''} fail</span> : <span className="good">All checks pass</span>}
              <span className="dim"> · {checks.filter((c) => c.assessment === 'unassessed').length} not assessed</span>
            </div>
            {fails.map((c) => <CheckRow key={c.key} c={c} />)}
            {fails.length && m?.checks.some((c) => c.assessment === 'fail') ? (
              <div className="repair">
                <button type="button" disabled={!!s.busy} onClick={s.runRepair}>Find the smallest change that passes</button>
                {s.repair ? (
                  <>
                    <p className="note">{s.repair.statement}</p>
                    {s.repair.results.map((r) => (
                      <button type="button" key={r.option_id} className="link-row" onClick={() => { s.setMode('develop'); s.generate(r.params, 'develop') }}>
                        {r.changes.join(' · ') || 'no change'} <span className="dim">change {Math.round(r.disruption * 100)}% · FAR {r.far.toFixed(2)}</span>
                      </button>
                    ))}
                  </>
                ) : null}
              </div>
            ) : null}
            <details className="more">
              <summary>Masses and locks ({v.option.masses.length})</summary>
              {v.option.masses.map((ms) => (
                <div key={ms.id} className={`mass ${s.selectedMass === ms.id ? 'on' : ''}`} onClick={() => s.setSelectedMass(ms.id)}>
                  <span>{ms.id}</span><span className="dim">{ms.floors} st · {ms.height_m} m</span>
                  <button type="button" className={s.locks.includes(ms.id) ? 'lock on' : 'lock'}
                    onClick={(e) => { e.stopPropagation(); s.toggleLock(ms.id) }}>{s.locks.includes(ms.id) ? 'locked' : 'lock'}</button>
                </div>
              ))}
            </details>
            <details className="more">
              <summary>All checks ({checks.length})</summary>
              {checks.map((c) => <CheckRow key={c.key} c={c} />)}
            </details>
            <details className="more">
              <summary>Operations</summary>
              <ol className="trace">{v.option.trace.map((t, i) => <li key={i} className={t.applied ? '' : 'dim'}><b>{t.op}</b> {t.reason}</li>)}</ol>
            </details>
            <div className="actions">
              <button type="button" onClick={s.pin} disabled={pinned}>{pinned ? 'In comparison' : 'Add to comparison'}</button>
              <button type="button" onClick={() => s.go('evaluate')}>Evaluate →</button>
            </div>
          </>
        ) : <p className="note">Set a recipe and press Generate.</p>}
      </aside>
    </div>
  )
}
