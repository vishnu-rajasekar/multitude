// Use case: what may be built here. The zoning envelope in 3D and every limit with its section.
import { MapView } from '../MapView'
import { fmt } from '../format'
import type { ZoningAnalysis } from '../contract/types'
import type { Study } from '../study'
import { SidePanel } from '../ui'

export function RulesPage({ s }: { s: Study }) {
  const z = s.zoning
  const za = z?.analysis
  if (!s.site || !za) return <Empty go={() => s.go('site')} />
  const fa = za.max_floor_area_m2
  const ftf = s.brief?.floor_to_floor_m ?? 3
  const hmax = Math.max(0, ...za.envelope.map((t) => t.top_m))
  return (
    <div className="page">
      <div className="canvas">
        <MapView context={s.site.context} siteBbl={s.site.site.bbl} envelope={z.envelope_geojson} streets={z.streets_geojson} />
        <div className="canvas-note">Blue volume: the zoning envelope. Blue lines: street frontages (thicker = wide street).</div>
      </div>
      <SidePanel id="rules" label="rules">
        <h1>What may be built</h1>
        <p className="lead">{s.site.site.address} · {za.district} · {za.lot_kind} lot · {fmt(za.lot_area_m2, 'm2')}</p>
        {!za.supported ? <p className="warn">{za.notes.join(' ')}</p> : (
          <>
            <div className="seg big">
              <button type="button" className={za.track === 'standard' ? 'on' : ''} onClick={() => s.setTrack('standard')}>Standard</button>
              <button type="button" className={za.track === 'qualifying_affordable' ? 'on' : ''} onClick={() => s.setTrack('qualifying_affordable')}>With affordable housing (UAP)</button>
            </div>
            <div className="headline">
              <div><small>Max floor area</small><b>{fmt(fa, 'm2')}</b></div>
              <div><small>Max FAR</small><b>{fmt((fa ?? 0) / za.lot_area_m2, 'ratio')}</b></div>
              <div><small>Max height</small><b>{fmt(hmax, 'm')}</b><small>{Math.floor(hmax / ftf)} storeys at {ftf} m</small></div>
            </div>
            <LimitsTable za={za} />
            {za.streets.length ? (
              <p className="note">
                Streets measured from lot lines: {za.streets.map((st) => (st.width_m ? `${st.width_m.toFixed(1)} m${st.wide ? ' (wide)' : ''}` : 'unknown')).join(', ')}.
                A wide street is 75 ft (22.9 m) or more.
              </p>
            ) : null}
            {za.notes.map((n) => <p key={n} className="warn">{n}</p>)}
          </>
        )}
        <details className="more">
          <summary>Not encoded yet</summary>
          <ul>{za.not_encoded.map((n) => <li key={n}>{n}</li>)}</ul>
          <p className="note">{za.as_of}. Values were read from the text and have not been checked by a zoning professional.</p>
        </details>
        <button type="button" className="primary wide" onClick={() => s.go('brief')}>Set the brief →</button>
      </SidePanel>
    </div>
  )
}

const PORTION: Record<string, string> = {
  'R6-wide': 'within 100 ft of wide street', 'R6-narrow': 'narrow street',
  'R7-wide': 'within 100 ft of wide street', 'R7-narrow': 'narrow street',
}
const GRID = ['far', 'min_base', 'max_base', 'max_height']

/** Limits that vary by lot portion as a grid (one column per portion); the rest as rows. */
function LimitsTable({ za }: { za: ZoningAnalysis }) {
  const portions = [...new Set(za.limits.filter((l) => l.portion).map((l) => l.portion))]
  const cell = (k: string, p: string) => za.limits.find((l) => l.key === k && l.portion === p)
  const rest = za.limits.filter((l) => !GRID.includes(l.key))
  return (
    <table className="limits">
      <thead>
        <tr><th />{portions.map((p) => <th key={p} className="num">{portions.length > 1 ? PORTION[p] ?? p : p}</th>)}<th /></tr>
      </thead>
      <tbody>
        {GRID.map((k) => {
          const first = cell(k, portions[0])
          return (
            <tr key={k}>
              <td>{first?.label}</td>
              {portions.map((p) => { const l = cell(k, p); return <td key={p} className="num" title={l?.note}>{l ? fmt(l.value, l.unit) : '–'}</td> })}
              <td className="sec">ZR {first?.section}</td>
            </tr>
          )
        })}
        {rest.map((l, i) => (
          <tr key={i} className={l.applies !== 'applied' ? 'dim' : ''}>
            <td title={l.note}>{l.label}</td>
            <td className="num" colSpan={portions.length}>{l.value === null ? '–' : fmt(l.value, l.unit, l.key === 'coverage' ? 'coverage' : '')}</td>
            <td className="sec">ZR {l.section}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function Empty({ go }: { go: () => void }) {
  return (
    <div className="page empty">
      <p>Pick a lot first.</p>
      <button type="button" className="primary" onClick={go}>Find a lot</button>
    </div>
  )
}
