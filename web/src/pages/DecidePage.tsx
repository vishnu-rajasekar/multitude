// Use case: compare and hand over. Options side by side, then the decision sheet or Rhino.
import { fmt, metric } from '../format'
import type { Study } from '../study'
import { Empty } from './RulesPage'

const ROWS: [string, string, 'metrics' | 'solar'][] = [
  ['gfa', 'Floor area', 'metrics'], ['far', 'FAR', 'metrics'], ['units_est', 'Homes, about', 'metrics'],
  ['coverage', 'Lot coverage', 'metrics'], ['max_height', 'Height', 'metrics'], ['open_ground', 'Open ground', 'metrics'],
  ['sun2h_mar21', 'Open ground with 2 h sun, 21 Mar', 'solar'], ['facade_sun_S_dec21', 'Sun on south walls, 21 Dec', 'solar'],
]

export function DecidePage({ s }: { s: Study }) {
  if (!s.site || !s.pid) return <Empty go={() => s.go('site')} />
  const views = s.compare.length ? s.compare : s.view ? [s.view] : []
  return (
    <div className="page page-decide">
      <div className="decide">
        <h1>Compare and hand over</h1>
        <p className="lead">Same lot, same brief. {s.compare.length ? `${s.compare.length} options in the comparison.` : 'Add options from Design to compare them.'}</p>
        {views.length ? (
          <table className="compare">
            <thead>
              <tr>
                <th />
                {views.map((v) => (
                  <th key={v.option.id} className={v.option.id === s.view?.option.id ? 'on' : ''}>
                    <button type="button" className="link" onClick={() => s.openOption(v.option.id)}>{v.option.id}</button>
                    <div className="dim">{v.option.family} · {v.option.params.floors} st{v.option.locks.length ? ` · ${v.option.locks.length} locked` : ''}</div>
                    {s.compare.some((c) => c.option.id === v.option.id) ? (
                      <button type="button" className="link dim" onClick={() => s.saveCompare(s.compare.filter((c) => c.option.id !== v.option.id))}>remove</button>
                    ) : null}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ROWS.map(([k, label, run]) => (
                <tr key={k}>
                  <td>{label}</td>
                  {views.map((v) => { const x = metric(v.runs[run]?.metrics, k); return <td key={v.option.id}>{x ? fmt(x.value, x.unit, k) : '–'}</td> })}
                </tr>
              ))}
              <tr>
                <td>Failing checks</td>
                {views.map((v) => {
                  const f = [...(v.runs.metrics?.checks ?? []), ...(v.runs.solar?.checks ?? [])].filter((c) => c.assessment === 'fail')
                  return <td key={v.option.id} className={f.length ? 'bad' : 'good'}>{f.length ? f.map((c) => c.label).join('; ') : 'none'}</td>
                })}
              </tr>
            </tbody>
          </table>
        ) : null}
        {s.view ? (
          <div className="handover">
            <h2>Hand over {s.view.option.id}</h2>
            <div className="actions">
              <button type="button" className="primary" onClick={s.sheet}>Decision sheet</button>
              <button type="button" onClick={s.rhino}>{s.rhinoHost ? 'Bake into Rhino' : 'Download for Rhino'}</button>
            </div>
            <p className="note">The decision sheet records the plan, numbers, checks, unknowns, sources and the alternatives considered.</p>
          </div>
        ) : null}
      </div>
    </div>
  )
}
