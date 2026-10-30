// Use case: how does it perform. Three modules, one tab each: climate, facade, structure.
import { useState } from 'react'
import { fmt, metric, SUN_SCALE } from '../format'
import { MapView } from '../MapView'
import type { Study } from '../study'
import { CheckRow, Chip, FindingCard, MetricRow, Seg, SidePanel } from '../ui'
import { ClimateCard } from './ClimateCard'
import { Empty } from './RulesPage'

type Tab = 'climate' | 'facade' | 'structure'
const CLIMATE_RULES = ['R3-court-sun', 'R4-cross-ventilation', 'R5-exposed-thermal-mass']
const FACADE_RULES = ['R1-south-overhang', 'R2-east-west-screens', 'R6-trombe-wall', 'R7-ews-glazing-by-facing']

export function EvaluatePage({ s }: { s: Study }) {
  const [tab, setTab] = useState<Tab>('climate')
  const [day, setDay] = useState('mar21')
  if (!s.site || !s.pid) return <Empty go={() => s.go('site')} />
  const v = s.view
  if (!v) return <div className="page empty"><p>Generate an option first.</p><button type="button" className="primary" onClick={() => s.go('design')}>Design</button></div>
  const m = v.runs.metrics?.metrics
  const sol = v.runs.solar?.metrics
  const st = v.runs.strategies?.findings ?? []
  // Studies an edit left for later are on their way; they are not "not run".
  const fresh = (k: string) => <Chip state={v.pending?.includes(k) ? 'updating' : v.freshness[k] ?? 'missing'} />

  return (
    <div className="page">
      <div className="canvas">
        <MapView context={s.site.context} siteBbl={s.site.site.bbl} masses={v.geojson}
          sun={tab === 'climate' ? v.solar_points?.[day] ?? null : null} />
        {tab === 'climate' ? (
          <div className="canvas-note legend">
            Direct sun on open ground, {day === 'mar21' ? '21 March' : '21 December'}:
            {SUN_SCALE.map(([h, c]) => <span key={h}><i style={{ background: c }} />{h} h</span>)}
          </div>
        ) : null}
      </div>
      <SidePanel id="evaluate" label="results">
        <h1>How it performs</h1>
        <p className="lead">{v.option.id} · studies {fresh('metrics')} {fresh('solar')} {fresh('strategies')} {fresh('structure')}</p>
        <div className="tabs">
          {(['climate', 'facade', 'structure'] as Tab[]).map((t) => (
            <button key={t} type="button" className={tab === t ? 'on' : ''} onClick={() => setTab(t)}>{t}</button>
          ))}
        </div>

        {tab === 'climate' ? (
          <>
            <div className="row2"><span>Day</span><Seg value={day} options={[['mar21', '21 Mar'], ['dec21', '21 Dec']]} onChange={setDay} /></div>
            {sol?.filter((x) => x.key.endsWith(day) && !x.key.startsWith('facade_sun')).map((x) => <MetricRow key={x.key} m={x} />)}
            <p className="note">Clear-sky direct sun on a 2 m grid every 15 minutes, with every surrounding building. Not daylight or comfort.</p>
            <h2>Climate</h2>
            {s.climate ? <ClimateCard c={s.climate} /> : null}
            <p className="note">Köppen Cfa near Dfa; IECC climate zone 4A (mixed humid), declared from published maps.</p>
            {st.filter((f) => CLIMATE_RULES.includes(f.rule_id)).map((f) => <FindingCard key={f.rule_id} f={f} />)}
          </>
        ) : null}

        {tab === 'facade' ? (
          <>
            <table className="grid">
              <thead><tr><th /><th>N</th><th>E</th><th>S</th><th>W</th></tr></thead>
              <tbody>
                <tr><td>Wall area</td>{['N', 'E', 'S', 'W'].map((f) => <td key={f}>{fmt(metric(m, `facade_${f}`)?.value, 'm2')}</td>)}</tr>
                <tr><td>Sun 21 Jun</td>{['N', 'E', 'S', 'W'].map((f) => <td key={f}>{fmt(metric(sol, `facade_sun_${f}_jun21`)?.value, 'h')}</td>)}</tr>
                <tr><td>Sun 21 Dec</td>{['N', 'E', 'S', 'W'].map((f) => <td key={f}>{fmt(metric(sol, `facade_sun_${f}_dec21`)?.value, 'h')}</td>)}</tr>
              </tbody>
            </table>
            <p className="note">Average direct sun hours on each facing, sampled every 3 m along every wall at every height band, with neighbours.</p>
            {['facade_lot_line', 'roof_area'].map((k) => { const x = metric(m, k); return x ? <MetricRow key={k} m={x} /> : null })}
            <h2>Strategies</h2>
            {st.filter((f) => FACADE_RULES.includes(f.rule_id)).map((f) => <FindingCard key={f.rule_id} f={f} />)}
          </>
        ) : null}

        {tab === 'structure' ? (
          <>
            <div className="row2"><span>System</span>
              <Seg value={s.brief?.structural_system ?? 'concrete_flat_slab'}
                options={[['concrete_flat_slab', 'concrete'], ['clt', 'CLT'], ['steel_composite', 'steel']]}
                onChange={(x) => s.brief && s.applyBrief({ ...s.brief, structural_system: x })} />
            </div>
            {v.runs.structure?.metrics.map((x) => <MetricRow key={x.key} m={x} />)}
            {v.runs.structure?.checks.map((c) => <CheckRow key={c.key} c={c} />)}
            {v.runs.structure?.findings.map((f) => <FindingCard key={f.rule_id} f={f} />)}
            <p className="note">Rules of thumb for early design: span-to-depth ratios, clear height, cores and overhangs. Not a structural design; wind, seismic and foundations are not assessed.</p>
          </>
        ) : null}

        <div className="actions"><button type="button" onClick={() => s.go('decide')}>Decide →</button></div>
      </SidePanel>
    </div>
  )
}
