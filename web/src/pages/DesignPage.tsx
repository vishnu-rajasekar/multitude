// Use case: shape options. The model fills the page; everything else sits in trays that fold away.
// An option is a recipe plus the edits made on it, so any change to the recipe keeps the edits.
import { useCallback, useMemo, useState } from 'react'
import { api } from '../api'
import type { DesignParams, Edit } from '../contract/types'
import { fmt, metric } from '../format'
import { MapView } from '../MapView'
import type { Study } from '../study'
import { CheckRow, Chip, Seg, SidePanel, Sides, Tray } from '../ui'
import { Viewport } from '../viewport/Viewport'
import { planArea } from '../viewport/edit-local'
import type { SceneData, Theme, VCurve, VMass } from '../viewport/engine'
import { EditList } from './EditList'
import { Empty } from './RulesPage'

const FAMILIES: [NonNullable<DesignParams['family']>, string][] = [['court', 'Court'], ['bars', 'Bars'], ['fill', 'Fill'], ['manual', 'Draw']]

/** One variation in words. */
function describe(p: DesignParams) {
  const words = [p.family === 'court' ? 'Court' : 'Bars', `${p.floors} storeys`, `${p.depth_m} m deep`]
  if (p.family === 'court') {
    if (p.passage_sides?.length) words.push(`passage ${p.passage_sides.join('+')}`)
    if (p.step_sides?.length) words.push(`${p.step_sides.join('+')} lower by ${p.step_floors}`)
  } else {
    words.push(p.bar_axis === 'east_west' ? 'E–W' : p.bar_axis === 'north_south' ? 'N–S' : 'along lot')
    if (p.connector) words.push('linked')
  }
  return words.join(', ')
}

export function DesignPage({ s, theme }: { s: Study; theme: Theme }) {
  const [canvas, setCanvas] = useState<'model' | 'map'>('model')
  const [sel, setSel] = useState<string[]>([])
  const [live, setLive] = useState<VMass[] | null>(null)
  const scene = useMemo<SceneData | null>(() => (s.local ? {
    site: s.local.site, context: s.local.context, unknownHeight: s.local.unknown_height_m,
    envelope: (s.zoning?.analysis.envelope ?? []).map((t) => ({ footprint: t.footprint as [number, number][][], base_m: t.base_m, top_m: t.top_m })),
  } : null), [s.local, s.zoning])
  // One lock state: a mass locked in the panel is locked in the viewport too, so verbs and hand
  // edits cannot move it (review round 4). `resync` puts back an edit the server refused.
  const { resync, draft } = s
  const masses = useMemo(() => {
    void resync
    return (draft?.masses ?? s.view?.option.masses ?? []).map((m) => ({ ...m, locked: s.locks.includes(m.id) }))
  }, [s.view, s.locks, draft, resync])
  const curves = useMemo(() => { void resync; return (s.view?.option.curves ?? []) as VCurve[] }, [s.view, resync])
  const { setSelectedMass, pid, locks, view, params } = s
  const onSelect = useCallback((ids: string[]) => { setSel(ids); setSelectedMass(ids[0] ?? null) }, [setSelectedMass])
  // What an edit would do, from the server, for the ghost while a command is being set up.
  const previewEdit = useCallback(async (edit: Edit) => {
    if (!pid) return null
    const r = await api.preview(pid, view ? params : { ...params, family: 'manual' }, locks, view?.option.id ?? null, [...(view?.option.edits ?? []), { ...edit, id: 'preview' }], false)
    return r.masses as VMass[]
  }, [pid, view, locks, params])
  const previewVerb = useCallback(async (verb: string, targets: string[], values: Record<string, number | string>) => {
    const edit: Edit = { id: 'preview', kind: 'verb', targets, params: { verb, ...values }, note: '', enabled: true }
    return previewEdit(edit)
  }, [previewEdit])
  if (!s.site || !s.pid) return <Empty go={() => s.go('site')} />

  const p = s.params
  const v = s.view
  // Numbers come from the server, or from the slider's preview; during a drag, a quick sum here.
  const runMetrics = s.draft?.metrics ?? v?.runs.metrics?.metrics
  const lot = s.zoning?.analysis.lot_area_m2 ?? 0
  const maxFa = s.zoning?.analysis.max_floor_area_m2 ?? null
  const liveGfa = live ? live.reduce((t, m) => t + planArea(m) * m.floors, 0) : null
  const checks = [...(s.draft?.checks ?? v?.runs.metrics?.checks ?? []), ...(s.draft ? [] : v?.runs.solar?.checks ?? [])]
  const fails = checks.filter((c) => c.assessment === 'fail')
  const pending = v?.pending ?? []
  const pinned = !!v && s.compare.some((c) => c.option.id === v.option.id)
  const hudFar = liveGfa !== null && lot ? liveGfa / lot : metric(runMetrics, 'far')?.value ?? null
  const hudGfa = liveGfa ?? metric(runMetrics, 'gfa')?.value ?? null
  const hudTop = live ? Math.max(0, ...live.map((m) => m.base_m + m.height_m)) : metric(runMetrics, 'max_height')?.value ?? null
  const shownMasses = live ?? s.draft?.masses ?? v?.option.masses ?? []
  const storeyTop = Math.max(0, ...shownMasses.map((m) => m.floors))

  const hud = (
    <>
      <span title={live ? 'A quick sum while you drag; the server confirms when you let go' : 'Floor area ratio'}>
        <span className="dim">FAR</span> {hudFar === null ? '–' : `${live ? '~' : ''}${hudFar.toFixed(2)}`}{maxFa && lot ? <span className="dim"> / {(maxFa / lot).toFixed(2)}</span> : null}
      </span>
      <span><span className="dim">Area</span> {hudGfa === null ? '–' : `${Math.round(hudGfa).toLocaleString('en-GB')} m²`}</span>
      <span><span className="dim">Top</span> {hudTop === null ? '–' : `${hudTop.toFixed(1)} m`}</span>
      {live ? null : fails.length ? <span className="bad">✕ {fails.length} fail</span> : v ? <span className="good">✓ pass</span> : null}
      {s.previewing ? <span className="dim">preview…</span> : s.saving ? <span className="dim">saving…</span> : pending.length ? <span className="dim" title={`Bringing up to date: ${pending.join(', ')}`}>studies…</span> : null}
    </>
  )

  const slider = <K extends keyof DesignParams>(k: K, label: string, min: number, max: number, step: number, unit = '') => {
    const value = Number(p[k] ?? 0)
    return (
      <label className="row2"><span>{label}</span>
        <input type="range" min={min} max={max} step={step} value={value} aria-label={label}
          onChange={(e) => s.previewParams({ ...p, [k]: Number(e.target.value) })} /><b>{value}{unit}</b></label>
    )
  }
  const choose = <K extends keyof DesignParams>(k: K, x: DesignParams[K]) => s.previewParams({ ...p, [k]: x })
  const family = p.family ?? 'court'
  // Recipes preview at once and wait for Regenerate. Draw changes no geometry, so it applies at once.
  const pickFamily = (f: NonNullable<DesignParams['family']>) => {
    if (f !== 'manual') { s.previewParams({ ...p, family: f }); return }
    if (v || s.draft?.masses.length) { s.keepShown(); s.commitParams({ ...p, family: f }) }
    else { s.revertParams(); s.setParams({ ...p, family: f }) }
  }
  const moved = !v ? family !== 'manual' : !s.sameParams(p, v.option.params)
  // Built under older rules or an older brief: the same settings would now give something else.
  const outOfDate = v?.freshness.geometry === 'stale'
  const changed = moved || outOfDate
  const ftf = s.brief?.floor_to_floor_m ?? 3
  const target = s.brief?.target_floor_area_m2.value ?? null
  const selected = shownMasses.filter((m) => sel.includes(m.id))
  const setStoreys = (delta: number) => {
    if (selected.some((m) => m.floors + delta < 1)) return
    s.addEdit({ id: `e-${Date.now().toString(36)}`, kind: 'storeys', targets: selected.map((m) => m.id), params: { delta }, note: '', enabled: true })
  }

  return (
    <div className="page page-model">
      <div className="canvas">
        {canvas === 'model' && scene ? (
          <Viewport scene={scene} masses={masses as VMass[]} curves={curves} floorToFloor={ftf} theme={theme} verbs={s.verbs} selected={sel}
            hud={hud} onEdit={s.addEdit} onSelect={onSelect} onLock={s.lockMasses} onUndo={s.undo} onRedo={s.redo}
            onLive={setLive} previewVerb={previewVerb} previewEdit={previewEdit} undoState={s.undoState} />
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
      <SidePanel id="design" label="design tray">
        <h1>Shape options</h1>

        <Tray id="massing" title="Massing" aside={v ? <span className="dim">{v.option.edits?.length ? `${v.option.edits.length} edit${v.option.edits.length > 1 ? 's' : ''} kept` : ''}</span> : null}>
          <div className="seg big" role="group" aria-label="Starting point">
            {FAMILIES.map(([f, label]) => (
              <button key={f} type="button" className={family === f ? 'on' : ''} disabled={!!s.busy}
                title={f === 'fill' ? 'The zoning envelope filled to your target' : f === 'manual' ? 'Set the recipe aside and keep the massing as it is' : `A ${label.toLowerCase()} recipe`}
                onClick={() => pickFamily(f)}>{label}</button>
            ))}
          </div>
          {family === 'court' || family === 'bars' ? (
            <>
              {slider('floors', 'Storeys', 1, 12, 1)}
              {slider('depth_m', 'Depth', 8, 16, 0.5, ' m')}
              {slider('edge_offset_m', 'Edge offset', 0, 6, 0.5, ' m')}
            </>
          ) : null}
          {family === 'court' ? (
            <>
              <div className="row2"><span>Passages</span><Sides label="Passages" value={p.passage_sides ?? []} onChange={(x) => choose('passage_sides', x)} /></div>
              <div className="row2"><span>Lower sides</span><Sides label="Lower sides" value={p.step_sides ?? []} onChange={(x) => choose('step_sides', x)} /></div>
              {p.step_sides?.length ? slider('step_floors', 'by storeys', 1, Math.max(1, (p.floors ?? 2) - 1), 1) : null}
            </>
          ) : null}
          {family === 'bars' ? (
            <>
              <div className="row2"><span>Bar direction</span>
                <Seg value={p.bar_axis ?? 'east_west'} options={[['east_west', 'E–W'], ['north_south', 'N–S'], ['site_long', 'along lot']]} onChange={(x) => choose('bar_axis', x)} /></div>
              <div className="row2"><span>Link bars</span>
                <Seg value={p.connector ? 'y' : 'n'} options={[['n', 'no'], ['y', 'yes']]} onChange={(x) => choose('connector', x === 'y')} /></div>
            </>
          ) : null}
          {family === 'fill' ? (
            <p className="note">Filled to {target ? `${Math.round(target).toLocaleString('en-GB')} m²` : 'the zoning maximum'}. Change the target on the Brief page; your edits are played again on the new fill.</p>
          ) : null}
          {family === 'manual' ? <p className="note">{v?.option.masses.length ? 'Recipe set aside: your massing stays as it is. Model on it with any command, or pick a recipe to generate again; what you drew is kept.' : 'An empty lot. Type Box or Polyline, or pick a recipe to generate first.'}</p> : null}
          <label className="row2"><span>Floor height</span>
            <input type="range" min={2.7} max={4.5} step={0.1} value={ftf} aria-label="Floor height"
              onChange={(e) => s.previewFloorHeight(Number(e.target.value))}
              onPointerUp={() => { s.keepShown(); s.applyBrief() }} onKeyUp={(e) => { if (e.key.startsWith('Arrow')) { s.keepShown(); s.applyBrief() } }} /><b>{ftf.toFixed(1)} m</b></label>
          {v && !v.option.generated && family !== 'manual' ? <p className="warn">Not built: {v.option.trace.find((t) => !t.applied)?.reason}</p> : null}
          {family !== 'manual' ? (
            <div className="actions regen">
              <button type="button" className={changed ? 'primary' : ''} disabled={!!s.busy || !changed} onClick={() => s.commitParams({ ...p })}>{v ? 'Regenerate' : 'Generate'}</button>
              {v && moved ? <button type="button" className="link dim" onClick={s.revertParams}>Revert</button> : null}
              <span className="dim">{!changed ? 'Up to date' : !moved ? 'Built under older rules' : v?.option.edits?.length ? `Preview. Keeps your ${v.option.edits.length} edit${v.option.edits.length > 1 ? 's' : ''}` : 'Preview, not saved yet'}</span>
            </div>
          ) : null}
          <div className="actions small">
            <button type="button" disabled={!!s.busy || !v} title={family === 'manual' ? 'Remove every mass and edit' : 'The same recipe with none of the edits'} onClick={() => s.generate(p, false)}>{family === 'manual' ? 'Empty the lot' : 'Drop my edits'}</button>
            <button type="button" disabled={!!s.busy} title="Builds 40 random court and bar versions of this lot and tests each one against the checks" onClick={s.runExplore}>Try 40 variations</button>
          </div>
          {s.explore ? (
            <details className="more" open>
              <summary>{s.explore.counts.acceptable} of {s.explore.counts.sampled} random variations pass the checks</summary>
              <p className="note">Most floor area first. Picking one replaces this massing and drops your edits; Undo brings them back.</p>
              {s.explore.shortlist.map((r) => (
                <button type="button" key={r.option_id} className="link-row" onClick={() => s.generate(r.params, false)}>
                  {describe(r.params)} <span className="dim">FAR {fmt(r.far, 'ratio')} · {fmt(r.units_est, 'count')} homes</span>
                </button>
              ))}
            </details>
          ) : null}
        </Tray>

        <Tray id="history" title="History" aside={v?.option.edits?.length ? (
          <button type="button" className="link dim" onClick={() => s.setEdits(() => [])}>clear</button>
        ) : null}>
          <EditList view={v} verbs={s.verbs} onChange={s.setEdits} />
        </Tray>

        {v ? (
          <>
            <Tray id="selection" title={selected.length ? `Selection (${selected.length})` : 'Masses'} aside={<span className="dim">{storeyTop} st max</span>}>
              {selected.length ? (
                <dl className="props">
                  <dt>Object</dt><dd>{selected.length === 1 ? selected[0].id : `${selected.length} masses`}</dd>
                  <dt>Storeys</dt>
                  <dd className="stepper">
                    <button type="button" aria-label="One storey fewer" onClick={() => setStoreys(-1)}>−</button>
                    <b>{selected.every((m) => m.floors === selected[0].floors) ? selected[0].floors : '·'}</b>
                    <button type="button" aria-label="One storey more" onClick={() => setStoreys(1)}>+</button>
                    {selected.length === 1 ? <span className="dim">{selected[0].height_m.toFixed(1)} m, base {selected[0].base_m.toFixed(1)} m</span> : null}
                  </dd>
                  <dt>Plan</dt><dd>{selected.reduce((t, m) => t + planArea(m as VMass), 0).toFixed(0)} m²</dd>
                </dl>
              ) : null}
              {v.option.masses.map((ms) => (
                <div key={ms.id} className={`mass ${sel.includes(ms.id) ? 'on' : ''}`} onClick={() => { if (!s.locks.includes(ms.id)) onSelect([ms.id]) }}>
                  <span>{ms.id}</span><span className="dim">{ms.floors} st</span>
                  <button type="button" className={s.locks.includes(ms.id) ? 'lock on' : 'lock'}
                    onClick={(e) => { e.stopPropagation(); s.toggleLock(ms.id); if (sel.includes(ms.id)) onSelect(sel.filter((x) => x !== ms.id)) }}>{s.locks.includes(ms.id) ? 'locked' : 'lock'}</button>
                </div>
              ))}
            </Tray>

            <Tray id="checks" title={fails.length ? `Checks · ${fails.length} fail` : 'Checks'} aside={<Chip state={fails.length ? 'fail' : 'pass'} />}>
              <div className="verdict">
                {fails.length ? <span className="bad">{fails.length} check{fails.length > 1 ? 's' : ''} fail</span> : <span className="good">All checks pass</span>}
                <span className="dim"> · {checks.filter((c) => c.assessment === 'unassessed').length} not assessed</span>
              </div>
              {fails.map((c) => <CheckRow key={c.key} c={c} />)}
              {fails.length && v.runs.metrics?.checks.some((c) => c.assessment === 'fail') ? (
                <div className="repair">
                  <button type="button" disabled={!!s.busy} onClick={s.runRepair}>Find the smallest change that passes</button>
                  {s.repair ? (
                    <>
                      <p className="note">{s.repair.statement}</p>
                      {s.repair.results.map((r) => (
                        <button type="button" key={r.option_id} className="link-row" onClick={() => s.generate(r.params, true)}>
                          {r.changes.join(' · ') || 'no change'} <span className="dim">change {Math.round(r.disruption * 100)}% · FAR {r.far.toFixed(2)}</span>
                        </button>
                      ))}
                    </>
                  ) : null}
                </div>
              ) : null}
              <details className="more">
                <summary>All checks ({checks.length})</summary>
                {checks.map((c) => <CheckRow key={c.key} c={c} />)}
              </details>
            </Tray>

            <Tray id="log" title="Operations" open={false}>
              <ol className="trace">{v.option.trace.map((t, i) => <li key={i} className={t.applied ? '' : 'dim'}><b>{t.op}</b> {t.reason}</li>)}</ol>
            </Tray>

            <footer className="panel-foot">
              <h2 className="option-id">{v.option.id}</h2>
              <div className="actions">
                <button type="button" onClick={s.pin} disabled={pinned}>{pinned ? 'In comparison' : 'Add to comparison'}</button>
                <button type="button" className="primary" onClick={() => s.go('evaluate')}>Evaluate →</button>
              </div>
            </footer>
          </>
        ) : null}
      </SidePanel>
    </div>
  )
}
