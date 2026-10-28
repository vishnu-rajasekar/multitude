// Use case: shape options. The model in 3D, the recipe, locks, and a short verdict per option.
import { useCallback, useMemo, useState } from 'react'
import type { DesignParams, Mass } from '../contract/types'
import { fmt, metric } from '../format'
import { MapView } from '../MapView'
import type { Study } from '../study'
import { CheckRow, Chip, Seg } from '../ui'
import { Viewport } from '../viewport/Viewport'
import type { SceneData } from '../viewport/engine'
import { Empty } from './RulesPage'
import { Verbs } from './Verbs'

type Side = NonNullable<DesignParams['passage_side']>
const SIDES: [Side | null, string][] = [[null, 'none'], ['N', 'N'], ['E', 'E'], ['S', 'S'], ['W', 'W']]

export function DesignPage({ s }: { s: Study }) {
  const [canvas, setCanvas] = useState<'model' | 'map'>('model')
  const [sel, setSel] = useState<string[]>([])
  const scene = useMemo<SceneData | null>(() => (s.local ? {
    site: s.local.site, context: s.local.context,
    envelope: (s.zoning?.analysis.envelope ?? []).map((t) => ({ footprint: t.footprint as [number, number][][], base_m: t.base_m, top_m: t.top_m })),
  } : null), [s.local, s.zoning])
  // One lock state: a mass locked in the panel is locked in the viewport too, so verbs and hand
  // edits cannot move it (review round 4).
  const masses = useMemo(() => (s.view?.option.masses ?? []).map((m) => (s.locks.includes(m.id) ? { ...m, locked: true } : m)), [s.view, s.locks])
  const { manualEdit, setSelectedMass } = s
  const onCommit = useCallback((ms: Mass[], note: string) => manualEdit(ms, note), [manualEdit])
  const onSelect = useCallback((ids: string[]) => { setSel(ids); setSelectedMass(ids[0] ?? null) }, [setSelectedMass])
  const { verbs, applyVerb } = s
  // Typed verbs: "Notch NE 6 6 2" fills the verb's parameters in catalogue order.
  const onUnknown = useCallback((text: string, ids: string[]) => {
    const [word, ...args] = text.trim().split(/\s+/)
    const spec = verbs.find((v) => v.name === word.toLowerCase())
    if (!spec) return false
    const keys = Object.keys(spec.params)
    const params: Record<string, number | string> = Object.fromEntries(keys.map((k) => [k, spec.params[k].default]))
    args.forEach((a, i) => { if (keys[i]) params[keys[i]] = Number.isNaN(Number(a)) ? a.toUpperCase() : Number(a) })
    applyVerb(spec.name, ids, params)
    return true
  }, [verbs, applyVerb])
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
        {canvas === 'model' && scene ? (
          <Viewport scene={scene} masses={masses as never} optionKey={String(s.epoch)} floorToFloor={s.brief?.floor_to_floor_m ?? 3}
            onCommit={onCommit as never} onSelect={onSelect} selected={sel} onUnknown={onUnknown} />
        ) : (
          <>
            <MapView context={s.site.context} siteBbl={s.site.site.bbl} masses={v?.geojson ?? null}
              envelope={s.zoning?.envelope_geojson} selectedMass={s.selectedMass} onSelectMass={s.setSelectedMass} />
            <div className="canvas-note">Grey: masses. Dark: locked. Blue: zoning envelope. Click a mass to select it.</div>
          </>
        )}
        <div className="canvas-switch">
          <button type="button" className={canvas === 'model' ? 'on' : ''} onClick={() => setCanvas('model')}>Model</button>
          <button type="button" className={canvas === 'map' ? 'on' : ''} onClick={() => setCanvas('map')}>Map</button>
        </div>
      </div>
      <aside className="panel">
        <h1>Shape options</h1>
        <div className="seg big">
          <button type="button" className={s.mode === 'explore' ? 'on' : ''} onClick={() => s.setMode('explore')}>New option</button>
          <button type="button" className={s.mode === 'develop' ? 'on' : ''} disabled={!v} onClick={() => s.setMode('develop')}>Develop this one</button>
        </div>

        <div className="fill-row">
          <button type="button" className="primary" disabled={!!s.busy} onClick={s.fillEnvelope}>Fill the envelope to the target</button>
          <small className="dim">{s.brief?.target_floor_area_m2.value ? `target ${Math.round(s.brief.target_floor_area_m2.value).toLocaleString('en-GB')} m²` : 'no target: up to the zoning maximum'}</small>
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

        {v && v.option.masses.some((m) => sel.includes(m.id)) ? (
          <div className="props">
            <h2>Properties</h2>
            {v.option.masses.filter((m) => sel.includes(m.id)).map((m) => (
              <dl key={m.id}>
                <dt>Object</dt><dd>{m.id} · {m.role}{m.locked ? ' · locked' : ''}</dd>
                <dt>Storeys</dt><dd>{m.floors} ({m.height_m.toFixed(1)} m)</dd>
                <dt>Base</dt><dd>{m.base_m.toFixed(1)} m</dd>
              </dl>
            ))}
            <p className="note">Gumball: arrows move, boxes scale (blue box = storeys), arc rotates. Or type Floors 6, Lift 1, Copy, Lock, Delete.</p>
          </div>
        ) : null}

        {v && canvas === 'model' ? (
          <Verbs verbs={s.verbs} selected={sel} busy={!!s.busy} onApply={(name, params) => s.applyVerb(name, sel, params)} />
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
