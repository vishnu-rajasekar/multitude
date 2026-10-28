import type { ExploreResult, OptionView, RepairResult } from './api'
import type { Brief, Declared, DesignParams, Finding, RefreshInfo, SiteAppraisal, SiteSummary } from './contract/types'
import { fmt, metric, SUN_SCALE } from './format'
import { CheckRow, Chip, Field, MetricRow, Section, Seg } from './ui'

// ---------------------------------------------------------------- site

export function SitePanel({ sites, appraisal, selected, onSelect }: {
  sites: SiteSummary[]; appraisal: SiteAppraisal[]; selected: string; onSelect: (bbl: string) => void
}) {
  return (
    <Section title="1 · Site" aside="3 candidates · PLUTO 26v2">
      {sites.map((s) => {
        const a = appraisal.find((x) => x.bbl === s.bbl)
        return (
          <button key={s.bbl} type="button" className={`site ${s.bbl === selected ? 'on' : ''}`} onClick={() => onSelect(s.bbl)}>
            <div className="site-head"><b>{s.address}</b><span>{s.zone_dist1}</span></div>
            <div className="dim">BBL {s.bbl} · {s.shape_note}</div>
            <div className="site-nums">
              <span>{fmt(s.site_area_m2, 'm2')}</span>
              <span>cap {fmt(metric(a?.metrics, 'capacity_gfa')?.value, 'm2')}</span>
              {a?.checks.map((c) => <span key={c.key} title={c.explanation}><Chip state={c.assessment} /> court</span>)}
            </div>
          </button>
        )
      })}
      <p className="note">Vacant in PLUTO does not mean available. Zoning after City of Yes is not encoded; the FAR cap is a declared input.</p>
    </Section>
  )
}

// ---------------------------------------------------------------- brief

function DeclaredInput({ label, d, step, onChange }: {
  label: string; d: Declared; step: number; onChange: (d: Declared) => void
}) {
  return (
    <Field label={label} hint={d.source}>
      <input type="number" step={step} value={d.value ?? ''} placeholder="not set"
        onChange={(e) => onChange({ ...d, value: e.target.value === '' ? null : Number(e.target.value), source: 'Designer input' })} />
      <small className="src">{d.unit} · {d.source}</small>
    </Field>
  )
}

export function BriefPanel({ brief, onChange, onApply, dirty, refresh }: {
  brief: Brief; onChange: (b: Brief) => void; onApply: () => void; dirty: boolean; refresh: RefreshInfo[] | null
}) {
  const set = (k: keyof Brief) => (d: Declared) => onChange({ ...brief, [k]: d })
  return (
    <Section title="2 · Brief" aside="residential · declared">
      <DeclaredInput label="FAR cap" d={brief.planning_far_cap!} step={0.01} onChange={set('planning_far_cap')} />
      <DeclaredInput label="Height limit" d={brief.max_height_m!} step={1} onChange={set('max_height_m')} />
      <DeclaredInput label="Avg home" d={brief.avg_unit_gia_m2!} step={5} onChange={set('avg_unit_gia_m2')} />
      <DeclaredInput label="Max depth" d={brief.max_floorplate_depth_m!} step={0.5} onChange={set('max_floorplate_depth_m')} />
      <button type="button" className="primary" disabled={!dirty} onClick={onApply}>Apply brief</button>
      {refresh?.length ? (
        <div className="refresh">
          {refresh.slice(0, 3).map((r) => (
            <div key={r.option_id}>
              {r.option_id}: {Object.entries(r.rerun).map(([s, why]) => `${s} rerun (${why.join(', ')})`).join('; ') || 'nothing rerun'}
              {r.reused.length ? `; reused ${r.reused.join(', ')}` : ''}
            </div>
          ))}
        </div>
      ) : null}
    </Section>
  )
}

// ---------------------------------------------------------------- design

type Side = NonNullable<DesignParams['passage_side']>

export function DesignPanel({ params, onParams, mode, onMode, current, locks, onToggleLock, selectedMass,
  onSelectMass, onGenerate, onExplore, explore, onPickExplore, busy }: {
  params: DesignParams; onParams: (p: DesignParams) => void
  mode: 'explore' | 'develop'; onMode: (m: 'explore' | 'develop') => void
  current: OptionView | null; locks: string[]; onToggleLock: (id: string) => void
  selectedMass: string | null; onSelectMass: (id: string | null) => void
  onGenerate: () => void; onExplore: () => void; explore: ExploreResult | null
  onPickExplore: (p: DesignParams) => void; busy: boolean
}) {
  const p = params
  const set = <K extends keyof DesignParams>(k: K, v: DesignParams[K]) => onParams({ ...p, [k]: v })
  const sides: [Side | null, string][] = [[null, 'none'], ['N', 'N'], ['E', 'E'], ['S', 'S'], ['W', 'W']]
  return (
    <Section title="3 · Design" aside={mode === 'develop' && current ? `from ${current.option.id}` : 'new option'}>
      <Seg value={mode} options={[['explore', 'Explore alternatives'], ['develop', 'Develop this option']]} onChange={onMode} />
      <Field label="Family">
        <Seg value={p.family ?? 'court'} options={[['court', 'perimeter court'], ['bars', 'parallel bars']]} onChange={(v) => set('family', v)} />
      </Field>
      <Field label={`Storeys ${p.floors}`}>
        <input type="range" min={2} max={12} value={p.floors} onChange={(e) => set('floors', Number(e.target.value))} />
      </Field>
      <Field label={`Depth ${p.depth_m} m`}>
        <input type="range" min={8} max={16} step={0.5} value={p.depth_m} onChange={(e) => set('depth_m', Number(e.target.value))} />
      </Field>
      <Field label={`Edge offset ${p.edge_offset_m} m`}>
        <input type="range" min={0} max={6} step={0.5} value={p.edge_offset_m} onChange={(e) => set('edge_offset_m', Number(e.target.value))} />
      </Field>
      {p.family === 'court' ? (
        <>
          <Field label="Open passage"><Seg value={p.passage_side ?? null} options={sides} onChange={(v) => set('passage_side', v)} /></Field>
          <Field label={`Step roof (−${p.step_floors})`}><Seg value={p.step_side ?? null} options={sides} onChange={(v) => set('step_side', v)} /></Field>
          {p.step_side ? (
            <Field label="Step by"><input type="range" min={1} max={Math.max(1, (p.floors ?? 2) - 1)} value={p.step_floors} onChange={(e) => set('step_floors', Number(e.target.value))} /></Field>
          ) : null}
        </>
      ) : (
        <>
          <Field label="Bar axis">
            <Seg value={p.bar_axis ?? 'east_west'} options={[['east_west', 'E–W'], ['north_south', 'N–S'], ['site_long', 'site']]} onChange={(v) => set('bar_axis', v)} />
          </Field>
          <Field label="Connect bars"><Seg value={p.connector ? 'y' : 'n'} options={[['n', 'no'], ['y', 'yes']]} onChange={(v) => set('connector', v === 'y')} /></Field>
        </>
      )}
      <div className="actions">
        <button type="button" className="primary" disabled={busy} onClick={onGenerate}>{mode === 'develop' ? 'Regenerate, keep locks' : 'Generate'}</button>
        <button type="button" disabled={busy} onClick={onExplore}>Explore 40</button>
      </div>

      {current?.option.masses.length ? (
        <div className="masses">
          <div className="dim">Masses · click to select · lock to keep</div>
          {current.option.masses.map((m) => (
            <div key={m.id} className={`mass ${selectedMass === m.id ? 'on' : ''}`} onClick={() => onSelectMass(m.id)}>
              <span>{m.id}</span><span className="dim">{m.floors} st · {m.height_m} m</span>
              <button type="button" className={locks.includes(m.id) ? 'lock on' : 'lock'}
                onClick={(e) => { e.stopPropagation(); onToggleLock(m.id) }}>{locks.includes(m.id) ? '■ locked' : '□ lock'}</button>
            </div>
          ))}
        </div>
      ) : null}

      {explore ? (
        <div className="explore">
          <div className="dim">
            seed {explore.seed} · budget {explore.budget} · {explore.runtime_ms.toFixed(0)} ms ·
            {' '}{explore.counts.acceptable} ok · {explore.counts.failed_checks} failed checks · {explore.counts.not_generated} not generated
          </div>
          {explore.shortlist.map((r) => (
            <button type="button" key={r.option_id} className="row pick" onClick={() => onPickExplore(r.params)}>
              <span className="label">{r.signature.split('|').slice(0, 3).join(' ')}</span>
              <span className="val">FAR {fmt(r.far, 'ratio')} · {fmt(r.units_est, 'count')} homes</span>
            </button>
          ))}
          <p className="note">{explore.note}</p>
        </div>
      ) : null}
    </Section>
  )
}

// ---------------------------------------------------------------- option

const HEAD = ['far', 'gfa', 'units_est', 'coverage', 'open_ground', 'max_height']

export function OptionPanel({ view, solarDay, onSolarDay, onPin, pinned, onRhino, rhinoHost, repair, onRepair, onPickRepair, busy, onSheet }: {
  view: OptionView | null; solarDay: string; onSolarDay: (d: string) => void
  onPin: () => void; pinned: boolean; onRhino: () => void; rhinoHost: boolean
  repair: RepairResult | null; onRepair: () => void; onPickRepair: (p: DesignParams) => void; busy: boolean
  onSheet: () => void
}) {
  if (!view) return <Section title="Option"><p className="note">Generate an option to see its metrics and studies.</p></Section>
  const { option, runs, freshness } = view
  const m = runs.metrics
  const s = runs.solar
  const st = runs.strategies
  const allChecks = [...(m?.checks ?? []), ...(s?.checks ?? [])]
  return (
    <>
      <Section title={`Option ${option.id}`} aside={option.family}>
        <div className="actions">
          <button type="button" onClick={onPin} disabled={pinned}>{pinned ? 'In compare' : 'Add to compare'}</button>
          <button type="button" onClick={onRhino} title={rhinoHost ? 'Bake into the Rhino document' : 'Download the Rhino payload (JSON)'}>
            {rhinoHost ? 'Bake to Rhino' : 'Rhino payload'}
          </button>
          <button type="button" onClick={onSheet} title="Printable record of this option, its evidence and the alternatives">Decision sheet</button>
        </div>
        {freshness.geometry === 'stale' ? (
          <p className="warn">Geometry is stale: the brief changed a value the grammar uses (floor height, court width or bar spacing). Regenerate this option.</p>
        ) : null}
        <div className="studies">
          <span>geometry <Chip state={freshness.geometry ?? 'missing'} /></span>
          {(['metrics', 'solar', 'strategies'] as const).map((k) => (
            <span key={k}>{k} <Chip state={freshness[k] ?? 'missing'} />{runs[k]?.exec_state === 'error' ? <Chip state="error" /> : null}
              <small className="dim"> {runs[k] ? `${runs[k]!.runtime_ms.toFixed(0)} ms` : ''}</small></span>
          ))}
        </div>
        {view.refresh ? (
          <div className="refresh">
            {Object.entries(view.refresh.rerun).map(([k, why]) => <div key={k}>{k}: ran ({why.join(', ')})</div>)}
            {view.refresh.reused.length ? <div>reused: {view.refresh.reused.join(', ')}</div> : null}
          </div>
        ) : null}
        {!option.generated ? <p className="warn">Not generated: {option.trace.find((t) => !t.applied)?.reason}</p> : null}
        {HEAD.map((k) => { const x = metric(m?.metrics, k); return x ? <MetricRow key={k} m={x} /> : null })}
      </Section>

      <Section title="Checks" aside={`${allChecks.filter((c) => c.assessment === 'fail').length} fail · ${allChecks.filter((c) => c.assessment === 'unassessed').length} unassessed`}>
        {allChecks.map((c) => <CheckRow key={c.key} c={c} />)}
        {m?.checks.some((c) => c.assessment === 'fail') ? (
          <div className="repair">
            <button type="button" className="primary" disabled={busy} onClick={onRepair}>Repair: nearest passing variant, keep locks</button>
            {repair ? (
              <>
                <p className="note">{repair.statement} {repair.method}{repair.runtime_ms ? `, ${repair.evaluated} variants in ${(repair.runtime_ms / 1000).toFixed(1)} s` : ''}. {repair.neighbourhood}</p>
                {repair.results.map((r) => (
                  <button type="button" key={r.option_id} className="row pick" onClick={() => onPickRepair(r.params)}>
                    <span className="label">{r.changes.join(' · ') || 'no change'}</span>
                    <span className="val">Δ {Math.round(r.disruption * 100)}% · FAR {r.far.toFixed(2)}</span>
                  </button>
                ))}
                {repair.disruption ? <p className="note">Δ = {repair.disruption}. Uses {repair.checks_used}</p> : null}
              </>
            ) : null}
          </div>
        ) : null}
      </Section>

      <Section title="Sun on open ground" aside={
        <Seg value={solarDay} options={[['mar21', '21 Mar'], ['dec21', '21 Dec']]} onChange={onSolarDay} />}>
        {s?.metrics.filter((x) => x.key.endsWith(solarDay)).map((x) => <MetricRow key={x.key} m={x} />)}
        <div className="legend">
          {SUN_SCALE.map(([v, c]) => <span key={v}><i style={{ background: c }} />{v}h</span>)}
        </div>
        <p className="note">Clear-sky direct sun, 2 m grid, 15 min steps, every building in the study area as context. Not daylight, radiation or comfort.</p>
      </Section>

      <Section title="Facade & envelope">
        {['facade_N', 'facade_E', 'facade_S', 'facade_W', 'facade_lot_line', 'roof_area', 'court_width', 'court_hw', 'bar_gap']
          .map((k) => { const x = metric(m?.metrics, k); return x ? <MetricRow key={k} m={x} /> : null })}
        <div className="dim" style={{ marginTop: 6 }}>Direct sun on walls, with context (clear sky)</div>
        {['jun21', 'dec21'].flatMap((d) => ['S', 'E', 'W', 'N'].map((f) => metric(s?.metrics, `facade_sun_${f}_${d}`)))
          .map((x) => (x ? <MetricRow key={x.key} m={x} /> : null))}
      </Section>

      <Section title="Strategies" aside="conditions → action → mechanism → check">
        {st?.findings.map((f) => <FindingCard key={f.rule_id} f={f} />)}
      </Section>

      <Section title="Operations" aside={option.method_version}>
        <ol className="trace">
          {option.trace.map((t, i) => (
            <li key={i} className={t.applied ? '' : 'dim'}><b>{t.op}</b> {t.applied ? '' : '(not applied) '}{t.reason}</li>
          ))}
        </ol>
      </Section>
    </>
  )
}

function FindingCard({ f }: { f: Finding }) {
  return (
    <details className="finding">
      <summary><Chip state={f.applies} /> <span className="label">{f.title}</span> <span className="dim">{f.target}</span></summary>
      <dl>
        <dt>Conditions</dt><dd>{f.conditions.join(' · ')}</dd>
        <dt>Action</dt><dd>{f.action}</dd>
        <dt>Mechanism</dt><dd>{f.mechanism}</dd>
        <dt>Calculated</dt><dd>{f.calculated}</dd>
        <dt>Missing</dt><dd>{f.missing_inputs.join(' · ') || 'none'}</dd>
        <dt>Next check</dt><dd>{f.next_check}</dd>
        <dt>Source</dt><dd className="dim">{f.source} ({f.rule_id} {f.rule_version})</dd>
      </dl>
    </details>
  )
}

// ---------------------------------------------------------------- compare

const CMP: [string, string][] = [['far', 'FAR'], ['units_est', 'Homes'], ['coverage', 'Coverage'],
  ['open_ground', 'Open ground'], ['max_height', 'Height'], ['facade_S', 'S facade']]

export function CompareTray({ views, onOpen, onRemove, currentId }: {
  views: OptionView[]; onOpen: (id: string) => void; onRemove: (id: string) => void; currentId: string | null
}) {
  return (
    <div className="tray">
      <div className="tray-title">Compare<small className="dim"> same site, same brief</small></div>
      {views.length === 0 ? <div className="dim tray-empty">Add up to four options to compare them side by side.</div> : null}
      {views.map((v) => {
        const fails = [...(v.runs.metrics?.checks ?? []), ...(v.runs.solar?.checks ?? [])].filter((c) => c.assessment === 'fail')
        return (
          <div key={v.option.id} className={`card ${v.option.id === currentId ? 'on' : ''}`}>
            <div className="card-head">
              <button type="button" className="link" onClick={() => onOpen(v.option.id)}>{v.option.id}</button>
              <button type="button" className="link" onClick={() => onRemove(v.option.id)}>×</button>
            </div>
            <div className="dim">{v.option.family} · {v.option.params.floors} st · {v.option.params.depth_m} m deep{v.option.locks.length ? ` · ${v.option.locks.length} locked` : ''}</div>
            {CMP.map(([k, l]) => { const x = metric(v.runs.metrics?.metrics, k); return <div className="row" key={k}><span className="label">{l}</span><span className="val">{x ? fmt(x.value, x.unit, k) : '–'}</span></div> })}
            <div className="row"><span className="label">2h sun 21 Mar</span><span className="val">{fmt(metric(v.runs.solar?.metrics, 'sun2h_mar21')?.value, 'ratio', 'sun2h_mar21')}</span></div>
            <div className="row"><span className="label">Fails</span><span className="val">{fails.length ? fails.map((c) => c.key).join(', ') : 'none'}</span></div>
          </div>
        )
      })}
    </div>
  )
}
