// Printable decision sheet: /sheet.html?pid=...&oid=...
// One page per option. Plan drawn as SVG from local metres, so it prints sharp at any scale.
import '@fontsource/ibm-plex-mono/400.css'
import '@fontsource/ibm-plex-mono/500.css'
import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import type { DesignOption, StudyRun } from './contract/types'
import { fmt, sunColor } from './format'
import { CheckRow, Chip, MetricRow, LogoMark } from './ui'
import './index.css'
import './sheet.css'

type Ring = [number, number][]
interface Sheet {
  sheet_version: string
  generated_utc: string
  commit: string | null
  project: { id: string; name: string }
  site: { bbl: string; address: string; zone_dist1: string; site_area_m2: number; pluto_lot_area_m2: number | null; pluto_version: string; shape_note: string; owner_name: string }
  study_area: string
  crs: string
  local_origin: { x: number; y: number }
  sources: { file: string; url: string; retrieved_utc: string; sha256: string }[]
  brief: Record<string, { value: number | null; unit: string; source: string } | number | string>
  option: DesignOption
  geometry: {
    site: Ring[]
    masses: { id: string; floors: number; height_m: number; locked: boolean; footprint: Ring[] }[]
    context: { height_m: number | null; footprint: Ring[] }[]
    sun_mar21: [number, number, number][]
  }
  runs: Partial<Record<'metrics' | 'solar' | 'strategies' | 'performance', StudyRun>>
  freshness: Record<string, string>
  exec_state: Record<string, { state: string; error: string | null }>
  alternatives: { id: string; family: string; floors: number; depth_m: number; locks: number; far: number | null; units_est: number | null; coverage: number | null; sun2h_mar21: number | null; fails: string[]; problems: string[] }[]
  unknowns: string[]
}

function Plan({ g }: { g: Sheet['geometry'] }) {
  const pts = [...g.site[0], ...g.masses.flatMap((m) => m.footprint[0])]
  const pad = 22
  const minx = Math.min(...pts.map((p) => p[0])) - pad
  const maxx = Math.max(...pts.map((p) => p[0])) + pad
  const miny = Math.min(...pts.map((p) => p[1])) - pad
  const maxy = Math.max(...pts.map((p) => p[1])) + pad
  const W = 640
  const s = W / (maxx - minx)
  const H = (maxy - miny) * s
  const X = (x: number) => (x - minx) * s
  const Y = (y: number) => (maxy - y) * s
  const path = (rings: Ring[]) => rings.map((r) => 'M' + r.map(([x, y]) => `${X(x).toFixed(1)},${Y(y).toFixed(1)}`).join('L') + 'Z').join('')
  const inView = (r: Ring) => r.some(([x, y]) => x > minx && x < maxx && y > miny && y < maxy)
  const centre = (r: Ring) => [r.reduce((a, p) => a + p[0], 0) / r.length, r.reduce((a, p) => a + p[1], 0) / r.length]
  const bar = 20
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="plan" role="img" aria-label="Plan of the option on its site">
      <defs>
        <pattern id="hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <line x1="0" y1="0" x2="0" y2="5" stroke="#000" strokeWidth="0.8" />
        </pattern>
        <clipPath id="frame"><rect width={W} height={H} /></clipPath>
      </defs>
      <g clipPath="url(#frame)">
        {g.context.filter((c) => inView(c.footprint[0])).map((c, i) => (
          <path key={i} d={path(c.footprint)} fill="#efefef" stroke="#bbb" strokeWidth="0.5" />
        ))}
        {g.sun_mar21.map(([x, y, h], i) => (
          <rect key={i} x={X(x - 1)} y={Y(y + 1)} width={2 * s} height={2 * s} fill={sunColor(h)} />
        ))}
        <path d={path(g.site)} fill="none" stroke="#000" strokeWidth="1.2" strokeDasharray="5 3" />
        {g.masses.map((m) => (
          <g key={m.id}>
            <path d={path(m.footprint)} fill={m.locked ? 'url(#hatch)' : '#fff'} fillOpacity={m.locked ? 1 : 0.92} stroke="#000" strokeWidth="1" />
            {(() => { const [cx, cy] = centre(m.footprint[0].slice(0, -1)); return (
              <text x={X(cx)} y={Y(cy)} className="tag" textAnchor="middle">{m.id.split('.').slice(-1)[0]} · {m.floors}st</text>
            ) })()}
          </g>
        ))}
      </g>
      <g transform={`translate(${W - 40}, 34)`}>
        <path d="M0,-22 L7,6 L0,1 L-7,6 Z" fill="#000" />
        <text y="20" textAnchor="middle" className="tag">N (grid)</text>
      </g>
      <g transform={`translate(16, ${H - 16})`}>
        <rect width={bar * s} height="4" fill="#000" />
        <rect x={bar * s} width={bar * s} height="4" fill="#fff" stroke="#000" strokeWidth="0.8" />
        <text y="-5" className="tag">0</text>
        <text x={bar * s} y="-5" className="tag" textAnchor="middle">{bar}</text>
        <text x={2 * bar * s} y="-5" className="tag" textAnchor="middle">{2 * bar} m</text>
      </g>
    </svg>
  )
}

function SheetPage() {
  const q = new URLSearchParams(window.location.search)
  const [d, setD] = useState<Sheet | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => {
    fetch(`/api/projects/${q.get('pid')}/options/${q.get('oid')}/sheet`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`${r.status} ${r.statusText}`))))
      .then(setD, (e: Error) => setErr(e.message))
  }, [])
  if (err) return <p className="warn">Could not load the sheet: {err}</p>
  if (!d) return <p className="dim">Loading…</p>
  const m = d.runs.metrics
  const checks = [...(m?.checks ?? []), ...(d.runs.solar?.checks ?? [])]
  const pick = ['far', 'gfa', 'units_est', 'coverage', 'open_ground', 'max_height', 'facade_N', 'facade_E', 'facade_S', 'facade_W', 'facade_lot_line']
  const declared = Object.entries(d.brief).filter(([, v]) => typeof v === 'object' && v !== null) as [string, { value: number | null; unit: string; source: string }][]
  return (
    <div className="sheet">
      <header className="sheet-head">
        <div className="sheet-brand"><LogoMark size={12} /><b>MULTITUDE</b> · decision sheet · RIBA Stage 1–2 feasibility</div>
        <div className="dim">{d.project.name} · {d.project.id} · option {d.option.id} · {d.generated_utc} · commit {d.commit ?? 'n/a'} · {d.sheet_version}</div>
        <button type="button" className="noprint" onClick={() => window.print()}>Print / save PDF</button>
      </header>
      <div className="sheet-grid">
        <div>
          <Plan g={d.geometry} />
          <div className="legend">
            <span><i style={{ background: '#fff', border: '1px solid #000' }} />proposed</span>
            <span><i className="hatch" />locked</span>
            <span><i style={{ background: '#efefef' }} />existing</span>
            {[0, 1.9, 2, 4, 6].map((h) => <span key={h}><i style={{ background: sunColor(h) }} />{h}h</span>)}
            <span className="dim">sun hours on open ground, 21 Mar, clear sky</span>
          </div>
          <h3>Site</h3>
          <p>{d.site.address} · BBL {d.site.bbl} · {d.site.zone_dist1} · {d.site.owner_name} · {d.site.shape_note}</p>
          <p>Lot polygon {fmt(d.site.site_area_m2, 'm2')} (PLUTO record {fmt(d.site.pluto_lot_area_m2, 'm2')}) · PLUTO {d.site.pluto_version} · {d.crs}, local origin {d.local_origin.x}, {d.local_origin.y}</p>
          <h3>Alternatives considered</h3>
          <table>
            <thead><tr><th>option</th><th>family</th><th>st</th><th>FAR</th><th>homes</th><th>cover</th><th>2h sun</th><th>fails</th><th>study problems</th></tr></thead>
            <tbody>
              {d.alternatives.map((a) => (
                <tr key={a.id} className={a.id === d.option.id ? 'sel' : ''}>
                  <td>{a.id}{a.id === d.option.id ? ' ◀' : ''}</td><td>{a.family}{a.locks ? ` (${a.locks} locked)` : ''}</td><td>{a.floors}</td>
                  <td>{fmt(a.far, 'ratio')}</td><td>{fmt(a.units_est, 'count')}</td><td>{fmt(a.coverage, 'ratio', 'coverage')}</td>
                  <td>{fmt(a.sun2h_mar21, 'ratio', 'sun2h_mar21')}</td><td>{a.fails.join(', ') || 'none'}</td><td>{a.problems.join(', ') || 'none'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h3>Operations</h3>
          <ol className="trace">{d.option.trace.map((t, i) => <li key={i} className={t.applied ? '' : 'dim'}><b>{t.op}</b> {t.reason}</li>)}</ol>
        </div>
        <div>
          <h3>Studies</h3>
          <div className="studies">{Object.entries(d.freshness).map(([k, v]) => (
            <span key={k}>{k} <Chip state={v} />{d.exec_state[k]?.state === 'error' ? <Chip state="error" /> : null}</span>
          ))}</div>
          {Object.entries(d.exec_state).filter(([, v]) => v.state === 'error').map(([k, v]) => (
            <p key={k} className="warn">{k} did not run: {v.error}. Its numbers are missing, not zero.</p>
          ))}
          <h3>Metrics</h3>
          {pick.map((k) => { const x = m?.metrics.find((y) => y.key === k); return x ? <MetricRow key={k} m={x} /> : null })}
          {d.runs.solar?.metrics.filter((x) => x.key.endsWith('mar21') || x.key.startsWith('facade_sun_S')).map((x) => <MetricRow key={x.key} m={x} />)}
          {d.runs.performance?.metrics.filter((x) => ['walls_assessed', 'daylit_rooms', 'heating', 'cooling', 'overheating'].includes(x.key)).map((x) => <MetricRow key={x.key} m={x} />)}
          {d.runs.performance?.metrics.length ? (
            <div className="perf-limits">
              <p><b>What the daylight and energy numbers are.</b> An early check on assumed rooms behind the outside walls, not the whole building, and not a LEED, LM-83 or energy code result. Compared with Radiance and EnergyPlus only on test rooms.</p>
              {d.runs.performance.assumptions.map((a) => <p key={a} className="dim">{a}</p>)}
            </div>
          ) : null}
          <h3>Checks</h3>
          {checks.map((c) => <CheckRow key={c.key} c={c} />)}
          <h3>Strategies</h3>
          {d.runs.strategies?.findings.map((f) => (
            <div key={f.rule_id} className="finding-print">
              <Chip state={f.applies} /> <b>{f.title}</b> <span className="dim">{f.target}</span>
              <div>{f.action}</div>
              <div className="dim">Next check: {f.next_check}</div>
            </div>
          ))}
          <h3>Brief (declared)</h3>
          {declared.map(([k, v]) => <div className="row" key={k}><span className="label">{k}</span><span className="val">{v.value ?? 'not set'} {v.unit}</span></div>)}
          <h3>Not known / not assessed</h3>
          <ul>{d.unknowns.map((u) => <li key={u}>{u}</li>)}</ul>
          <h3>Sources</h3>
          <ul className="dim">{d.sources.map((s) => <li key={s.file}>{s.file} · retrieved {s.retrieved_utc} · sha256 {s.sha256}…</li>)}</ul>
        </div>
      </div>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(<StrictMode><SheetPage /></StrictMode>)
