// Use case: how does it perform. One tab per kind of question: climate, sun, daylight, energy,
// comfort, facade, structure.
import { useEffect, useMemo, useState } from 'react'
import { api, type ClimateCharts, type EnvelopeInfo, type RoomResult } from '../api'
import { fmt, metric, SUN_SCALE } from '../format'
import { MapView } from '../MapView'
import type { Study } from '../study'
import { CheckRow, Chip, FindingCard, MetricRow, Seg, SidePanel } from '../ui'
import { ClimateCard } from './ClimateCard'
import { ClimateBoard } from './ClimateCharts'
import { DEFAULT_ENVELOPE, FacadePanel } from './FacadePanel'
import { FacadeSection } from './FacadeSection'
import { GlazingPanel } from './GlazingPanel'
import { Empty } from './RulesPage'
import { BANDS, band, inkOn } from '../bands'
import { BandLegend, RoomsView, type RoomScale } from './RoomsView'

type Tab = 'climate' | 'sun' | 'daylight' | 'energy' | 'comfort' | 'facade' | 'structure'
const TABS: Tab[] = ['climate', 'sun', 'daylight', 'energy', 'comfort', 'facade', 'structure']
const CLIMATE_RULES = ['R3-court-sun', 'R4-cross-ventilation', 'R5-exposed-thermal-mass']
const FACADE_RULES = ['R1-south-overhang', 'R2-east-west-screens', 'R6-trombe-wall', 'R7-ews-glazing-by-facing']
const FACINGS = ['N', 'E', 'S', 'W']
const pct = (v: number) => `${Math.round(v * 100)}%`

type Std = 'us' | 'eu'
const STDS: [Std, string][] = [['us', 'US (LM-83, ASHRAE 55)'], ['eu', 'Europe (EN 17037, EN 16798-1)']]
const EN_LEVEL = ['none', 'minimum', 'medium', 'high']

type Part = 'light' | 'view' | 'sun' | 'glare'
const PARTS: [Part, string][] = [['light', 'Daylight'], ['view', 'View out'], ['sun', 'Sunlight'], ['glare', 'Glare']]

const SCALES: Record<'da' | 'sda' | 'en' | 'heat' | 'cool' | 'over' | 'overEn' | 'view' | 'sun' | 'glare', RoomScale> = {
  // The floor view: each point's share of daytime hours (8:00 to 18:00) with at least 300 lux.
  da: { value: (r) => r.sda, points: (r) => r.pts, lo: 0, hi: 1, title: 'Daylight: share of daytime hours with 300 lux or more', label: (r) => `${pct(r.sda)} of the floor is daylit. Sees ${pct(r.sky)} of the sky.` },
  sda: { value: (r) => r.sda, lo: 0, hi: 1, title: 'Share of floor daylit', label: (r) => `${pct(r.sda)} of the floor is daylit. Sees ${pct(r.sky)} of the sky.` },
  en: { value: (r) => r.en300 ?? 0, lo: 0, hi: 1, title: 'Share of floor at 300 lux for half the daylight hours (EN 17037)', label: (r) => `${pct(r.en300 ?? 0)} of the floor reaches 300 lux for half the daylight hours: EN 17037 ${EN_LEVEL[r.en ?? 0]}.` },
  view: { value: (r) => (r.view ?? 0) / 3, lo: 0, hi: 1, title: 'View out (EN 17037): none, minimum, medium, high', label: (r) => `View out ${EN_LEVEL[r.view ?? 0]}: ${r.view_deg ?? 0}° wide, ${r.view_m == null ? 'nothing within 200 m' : `${r.view_m} m to the nearest building`}, ${r.layers ?? 0} of 3 layers.` },
  sun: { value: (r) => r.sun_h ?? 0, lo: 0, hi: 6, title: 'Hours of sun at the window on 21 March (EN 17037)', label: (r) => `${(r.sun_h ?? 0).toFixed(1)} h of sun on 21 March: EN 17037 ${EN_LEVEL[r.sun ?? 0]}.` },
  glare: { value: (r) => r.glare_share ?? 0, lo: 0, hi: 0.2, title: 'Share of daytime hours with disturbing glare (probability over 0.45), no blinds', label: (r) => `Glare probability over 0.45 for ${pct(r.glare_share ?? 0)} of 8:00 to 18:00: EN 17037 ${EN_LEVEL[r.glare ?? 0]}.` },
  overEn: { value: (r) => r.over_en ?? 0, lo: 0, hi: 800, title: 'Hours a year over the EN 16798-1 Category II limit, no cooling', label: (r) => `${r.over_en ?? 0} h a year over the EN 16798-1 Category II limit, no cooling.` },
  heat: { value: (r) => r.heat, lo: 0, hi: 70, title: 'Heating a year, per m² of room', label: (r) => `Heating ${r.heat.toFixed(0)} kWh/m² a year.` },
  cool: { value: (r) => r.cool, lo: 0, hi: 40, title: 'Cooling a year, per m² of room', label: (r) => `Cooling ${r.cool.toFixed(0)} kWh/m² a year.` },
  over: { value: (r) => r.over, lo: 0, hi: 800, title: 'Hours a year over the comfort limit, no cooling', label: (r) => `${r.over} h a year over the comfort limit, no cooling.` },
}

/** Storey by facing, numbers on top of the same colours as the 3D view: the table twin of the picture. */
function StoreyTable({ rooms, scale, show }: { rooms: RoomResult[]; scale: RoomScale; show: (v: number) => string }) {
  const rows = useMemo(() => {
    const storeys = [...new Set(rooms.map((r) => r.storey))].sort((a, b) => b - a)
    return storeys.map((st) => ({
      st,
      cells: FACINGS.map((f) => {
        const here = rooms.filter((r) => r.storey === st && r.facing === f)
        if (!here.length) return null
        const w = here.reduce((a, r) => a + r.wall_m2, 0)
        return here.reduce((a, r) => a + scale.value(r) * r.wall_m2, 0) / w
      }),
    }))
  }, [rooms, scale])
  return (
    <table className="storey-table" data-storey-table>
      <thead><tr><th>Storey</th>{FACINGS.map((f) => <th key={f}>{f}</th>)}</tr></thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.st}>
            <td>{r.st}</td>
            {r.cells.map((v, i) => {
              if (v === null) return <td key={i} className="dim">–</td>
              const f = (v - scale.lo) / Math.max(1e-6, scale.hi - scale.lo)
              return <td key={i} style={{ background: BANDS[band(f)], color: inkOn(f) }}>{show(v)}</td>
            })}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function ScaleNote({ scale, unit }: { scale: RoomScale; unit: (v: number) => string }) {
  return (
    <>
      <BandLegend scale={scale} unit={unit} />
      <div className="canvas-note">Drag or right-drag to turn, Shift+drag or middle-drag to pan, wheel to zoom.</div>
    </>
  )
}

export function EvaluatePage({ s }: { s: Study }) {
  const [tab, setTab] = useState<Tab>('climate')
  const [day, setDay] = useState('mar21')
  const [load, setLoad] = useState<'heat' | 'cool'>('heat')
  const [std, setStd] = useState<Std>('us')
  const [part, setPart] = useState<Part>('light')
  const [charts, setCharts] = useState<ClimateCharts | null>(null)
  const bbl = s.site?.site.bbl
  const [envInfo, setEnvInfo] = useState<EnvelopeInfo | null>(null)
  const ev = s.brief?.envelope ?? DEFAULT_ENVELOPE
  const gz = s.brief?.glazing
  // The facade's working, for the section and the panel: the south-facing ratio stands for the facade.
  const envKey = JSON.stringify([ev, gz?.layout, gz?.wwr_by_facing?.S ?? gz?.wwr])
  useEffect(() => {
    let live = true
    api.envelope({ system: ev.system, frame: ev.frame, glass: ev.glass, layout: gz?.layout ?? 'punched', wwr: gz?.wwr_by_facing?.S ?? gz?.wwr ?? 0.4 })
      .then((x) => { if (live) setEnvInfo(x) }).catch(() => { if (live) setEnvInfo(null) })
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [envKey])
  useEffect(() => {
    if (!bbl) return
    let live = true
    api.climateCharts(bbl).then((c) => { if (live) setCharts(c) }).catch(() => { if (live) setCharts(null) })
    return () => { live = false }
  }, [bbl])
  const outdoors = useMemo(() => {
    if (!charts) return null
    const months = Array.from({ length: 12 }, () => [0, 0])
    const starts = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334, 365]
    charts.year.utci_shade_c.forEach((u, i) => {
      const d = Math.floor(i / 24); let m = 0
      while (starts[m + 1] <= d) m++
      months[m][1]++
      if (u >= 9 && u <= 26) months[m][0]++
    })
    return { year: months.reduce((a, m) => a + m[0], 0) / 8760, months: months.map((m) => m[0] / m[1]) }
  }, [charts])
  if (!s.site || !s.pid) return <Empty go={() => s.go('site')} />
  const v = s.view
  if (!v) return <div className="page empty"><p>Generate an option first.</p><button type="button" className="primary" onClick={() => s.go('design')}>Design</button></div>
  const m = v.runs.metrics?.metrics
  const sol = v.runs.solar?.metrics
  const st = v.runs.strategies?.findings ?? []
  const perf = v.runs.performance
  const pm = perf?.metrics
  const rooms = v.rooms ?? []
  // Studies an edit left for later are on their way; they are not "not run".
  const failed = (k: string) => v.runs[k as keyof typeof v.runs]?.exec_state === 'error'
  const fresh = (k: string) => <Chip state={failed(k) ? 'error' : v.pending?.includes(k) ? 'updating' : v.freshness[k] ?? 'missing'} />
  const perfWaiting = v.pending?.includes('performance') || !perf
  const perfFailed = perf?.exec_state === 'error'
  const perfMissing = perfFailed ? <p className="warn">This study did not run: {perf?.error}. Its numbers are missing, not zero.</p> : null
  const roomTab = tab === 'daylight' || tab === 'energy' || tab === 'comfort'
  const enPart = tab === 'daylight' && std === 'eu' && part !== 'light' ? part : null
  const scale = enPart ? SCALES[enPart] : tab === 'daylight' ? SCALES.da : tab === 'energy' ? (load === 'heat' ? SCALES.heat : SCALES.cool) : std === 'eu' ? SCALES.overEn : SCALES.over
  const stdRow = <div className="row2"><span>Standard</span><Seg value={std} options={STDS} onChange={setStd} /></div>
  const show = tab === 'daylight' ? pct : (x: number) => x.toFixed(0)
  const unit = enPart === 'view' ? (x: number) => EN_LEVEL[Math.round(x * 3)] : enPart === 'sun' ? (x: number) => `${x.toFixed(0)} h` : tab === 'daylight' ? pct : tab === 'comfort' ? (x: number) => `${x.toFixed(0)} h` : (x: number) => `${x.toFixed(0)} kWh/m²`
  const byFacing = (prefix: string, label: string, u: string, key = (f: string) => `${prefix}_${f}`) => (
    <tr><td>{label}</td>{FACINGS.map((f) => { const x = metric(pm, key(f)); return <td key={f}>{x ? fmt(x.value, u, key(f)) : '–'}</td> })}</tr>
  )

  return (
    <div className="page">
      <div className="canvas">
        {tab === 'climate' ? <ClimateBoard d={charts} /> : null}
        {roomTab && rooms.length ? (
          <>
            <RoomsView rooms={rooms} masses={v.option.masses} local={s.local} scale={scale} layout={s.brief?.glazing?.layout} />
            <ScaleNote scale={scale} unit={unit} />
          </>
        ) : null}
        {roomTab && !rooms.length ? <div className="climate-board"><p className="note">{perfFailed ? `This study did not run: ${perf?.error}` : perfWaiting ? 'Working out the rooms…' : 'No outside wall here can hold the assumed room.'}</p></div> : null}
        {tab === 'facade' && envInfo ? <div className="section-board"><FacadeSection info={envInfo} /></div> : null}
        {tab === 'sun' || tab === 'structure' ? (
          <MapView context={s.site.context} siteBbl={s.site.site.bbl} masses={v.geojson}
            sun={tab === 'sun' ? v.solar_points?.[day] ?? null : null} />
        ) : null}
        {tab === 'sun' ? (
          <div className="canvas-note legend">
            Direct sun on open ground, {day === 'mar21' ? '21 March' : '21 December'}:
            {SUN_SCALE.map(([h, c]) => <span key={h}><i style={{ background: c }} />{h} h</span>)}
          </div>
        ) : null}
      </div>
      <SidePanel id="evaluate" label="results">
        <h1>How it performs</h1>
        <p className="lead">{v.option.id} · studies {fresh('metrics')} {fresh('solar')} {fresh('strategies')} {fresh('structure')} {fresh('performance')}</p>
        <div className="tabs">
          {TABS.map((t) => (
            <button key={t} type="button" className={tab === t ? 'on' : ''} onClick={() => setTab(t)}>{t}</button>
          ))}
        </div>

        {tab === 'climate' ? (
          <>
            {s.climate ? <ClimateCard c={s.climate} /> : null}
            <p className="note">Köppen Cfa near Dfa; IECC climate zone 4A (mixed humid), declared from published maps.</p>
            {st.filter((f) => CLIMATE_RULES.includes(f.rule_id)).map((f) => <FindingCard key={f.rule_id} f={f} />)}
          </>
        ) : null}

        {tab === 'sun' ? (
          <>
            <div className="row2"><span>Day</span><Seg value={day} options={[['mar21', '21 Mar'], ['dec21', '21 Dec']]} onChange={setDay} /></div>
            {sol?.filter((x) => x.key.endsWith(day) && !x.key.startsWith('facade_sun')).map((x) => <MetricRow key={x.key} m={x} />)}
            <p className="note">Clear-sky direct sun on a 2 m grid every 15 minutes, with every surrounding building. Not daylight or comfort.</p>
          </>
        ) : null}

        {roomTab ? perfMissing : null}
        {roomTab && s.brief ? <GlazingPanel brief={s.brief} busy={!!s.busy} apply={(b) => { void s.applyBrief(b) }} /> : null}

        {tab === 'daylight' ? (
          <>
            <div className="hero-row">
              <div><b>{fmt(metric(pm, 'daylit_rooms')?.value, 'share', 'daylit_rooms')}</b><span>rooms with enough daylight, IES LM-83 (US)</span></div>
              <div><b>{fmt(metric(pm, 'en17037_rooms')?.value, 'share', 'en17037_rooms')}</b><span>rooms meeting EN 17037 minimum (Europe)</span></div>
            </div>
            <p className="note">LM-83: a room counts when at least 55% of its floor reaches 300 lux for half of 8:00 to 18:00. EN 17037: half the floor must reach 300 lux and 95% of it 100 lux, each for half of the daylight hours (medium 500/300, high 750/500). Both with this lot's neighbours and weather. {fmt(metric(pm, 'walls_assessed')?.value, 'share', 'walls_assessed')} of the outside walls could hold the assumed room and have an outlook; the rest are not counted.</p>
            {stdRow}
            {std === 'eu' ? (
              <>
                <div className="hero-row en-parts" data-en-parts>
                  <div><b>{fmt(metric(pm, 'en17037_view')?.value, 'share', 'en17037_view')}</b><span>view out, at least minimum</span></div>
                  <div><b>{fmt(metric(pm, 'en17037_sun')?.value, 'share', 'en17037_sun')}</b><span>sunlight, 1.5 h on 21 March</span></div>
                  <div><b>{fmt(metric(pm, 'en17037_glare')?.value, 'share', 'en17037_glare')}</b><span>glare, bare window</span></div>
                </div>
                <div className="row2"><span>Show</span><Seg value={part} options={PARTS} onChange={setPart} /></div>
              </>
            ) : null}
            <h2>By storey and facing: {enPart ? SCALES[enPart].title : std === 'eu' ? 'share of floor at 300 lux (EN 17037)' : 'share of floor daylit (LM-83)'}</h2>
            <StoreyTable rooms={rooms} scale={enPart ? SCALES[enPart] : std === 'eu' ? SCALES.en : SCALES.sda} show={enPart === 'sun' ? (x: number) => `${x.toFixed(1)} h` : enPart === 'view' ? (x: number) => EN_LEVEL[Math.round(x * 3)] : pct} />
            {std === 'eu' ? <p className="note">EN 17037's other parts, room by room. View out: sight angle 14/28/54°, nearest building 6/20/50 m and layers seen (sky, landscape, ground), from the middle of the room at seated eye height. Sunlight: hours of sun at the window on 21 March, counting the sun above 19° (Madrid's value in the standard; New York is not listed, so this is declared), 1.5/3/4 h. Glare: simplified glare probability from the light at the eyes facing the window, with no blinds; the standard expects blinds to be used, so read this as the bare window. Rooms meeting each part at least at minimum are counted above.</p> : null}
            <p className="note">Tested on 191 rooms across three lots with punched windows at 40%, this reads on average 2.6 points from a strict Radiance run (Radiance at ordinary settings: 2.3) and gives the same 55% verdict for 93% of rooms; ribbon, floor-to-ceiling and paired windows, and sites with no neighbours, read 1.8 to 4.2. Light off the street and the neighbours' walls follows what they face and the sky they see. Other layouts and ratios use Radiance tables calculated at steps and blended between them; the blend costs about as much as Radiance's own run-to-run noise. Lifted masses and plans with holes were not in that test. It assumes one standard room and no blinds: an early check, not a LEED or LM-83 result.</p>
            <details className="more"><summary>Assumptions</summary>{perf?.assumptions.map((a) => <p key={a} className="note">{a}</p>)}</details>
          </>
        ) : null}

        {tab === 'energy' ? (
          <>
            <div className="hero-row">
              <div><b>{fmt(metric(pm, 'heating')?.value, 'kWh/m2')}</b><span>heating a year</span></div>
              <div><b>{fmt(metric(pm, 'cooling')?.value, 'kWh/m2')}</b><span>cooling a year</span></div>
            </div>
            <div className="row2"><span>Show</span><Seg value={load} options={[['heat', 'Heating'], ['cool', 'Cooling']]} onChange={setLoad} /></div>
            <StoreyTable rooms={rooms} scale={load === 'heat' ? SCALES.heat : SCALES.cool} show={show} />
            <table className="grid">
              <thead><tr><th /><th>N</th><th>E</th><th>S</th><th>W</th></tr></thead>
              <tbody>{byFacing('heating', 'Heating', 'kWh/m2')}{byFacing('cooling', 'Cooling', 'kWh/m2')}</tbody>
            </table>
            <p className="note">Heat to add or remove per m² of room, before any system: not bills or carbon. On eight test rooms in open sky, total error against EnergyPlus was 2% for heating and 5% for cooling; the worst single room was 9% and 13%. Ground floors and shaded rooms have not been compared yet.</p>
            <details className="more"><summary>Assumptions</summary>{perf?.assumptions.map((a) => <p key={a} className="note">{a}</p>)}</details>
          </>
        ) : null}

        {tab === 'comfort' ? (
          <>
            <div className="hero-row">
              <div><b>{fmt(metric(pm, 'overheating')?.value, 'h')}</b><span>over the ASHRAE 55 limit (US), no cooling</span></div>
              <div><b>{fmt(metric(pm, 'overheating_en')?.value, 'h')}</b><span>over the EN 16798-1 Category II limit (Europe)</span></div>
            </div>
            {stdRow}
            <h2>Indoors: hours over the {std === 'eu' ? 'EN 16798-1' : 'ASHRAE 55'} limit, by storey and facing</h2>
            <StoreyTable rooms={rooms} scale={std === 'eu' ? SCALES.overEn : SCALES.over} show={show} />
            <table className="grid">
              <thead><tr><th /><th>N</th><th>E</th><th>S</th><th>W</th></tr></thead>
              <tbody>{byFacing('over', 'Hours', 'h')}</tbody>
            </table>
            <p className="note">Free-running rooms with windows opened when it helps, against the ASHRAE 55 adaptive limit (80% acceptable) or the EN 16798-1 (ISO 17772-1) adaptive limit for Category II, normal expectation (comfort temperature 0.33 x the weighted running mean + 18.8, plus 3 K). Operative temperature; hours outside the standard's range of outdoor temperatures do not count. No shade, fans or cooling. On eight test rooms the total was off by 9% against EnergyPlus, and one room by up to 31%. The 200 h line is a screen, not a standard's limit.</p>
            <h2>Outdoors, in the shade</h2>
            {outdoors ? (
              <>
                <div className="row"><span className="label">Hours with no heat or cold stress</span><span className="kind kind-calculated">calc</span><span className="val">{pct(outdoors.year)}</span></div>
                <table className="grid">
                  <thead><tr>{['J', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D'].map((x, i) => <th key={i}>{x}</th>)}</tr></thead>
                  <tbody><tr>{outdoors.months.map((x, i) => <td key={i}>{Math.round(x * 100)}</td>)}</tr></tbody>
                </table>
                <p className="note">Share of each month's hours with UTCI 9 to 26 °C, from air, humidity and wind in the weather file. Sun on the skin and sheltered courts are not modelled yet; the climate tab shows it hour by hour.</p>
              </>
            ) : null}
          </>
        ) : null}

        {tab === 'facade' ? (
          <>
            {s.brief ? <FacadePanel brief={s.brief} info={envInfo} busy={!!s.busy} apply={(b) => { void s.applyBrief(b) }} /> : null}
            <h2>Facades by facing</h2>
            <table className="grid">
              <thead><tr><th /><th>N</th><th>E</th><th>S</th><th>W</th></tr></thead>
              <tbody>
                <tr><td>Wall area</td>{FACINGS.map((f) => <td key={f}>{fmt(metric(m, `facade_${f}`)?.value, 'm2')}</td>)}</tr>
                <tr><td>Sun 21 Jun</td>{FACINGS.map((f) => <td key={f}>{fmt(metric(sol, `facade_sun_${f}_jun21`)?.value, 'h')}</td>)}</tr>
                <tr><td>Sun 21 Dec</td>{FACINGS.map((f) => <td key={f}>{fmt(metric(sol, `facade_sun_${f}_dec21`)?.value, 'h')}</td>)}</tr>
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
