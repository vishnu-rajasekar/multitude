// Climate of the site from the typical-year weather file: monthly temperature ranges and the
// few numbers the climate rules read. One series, so one ink colour; hover a month for values.
import type { ClimateSummary } from '../api'

const W = 320, H = 130, PAD = { l: 26, r: 6, t: 8, b: 18 }

export function ClimateCard({ c }: { c: ClimateSummary }) {
  const lo = Math.floor(Math.min(...c.monthly.map((m) => m.mean_min_c)) / 5) * 5
  const hi = Math.ceil(Math.max(...c.monthly.map((m) => m.mean_max_c)) / 5) * 5
  const y = (t: number) => PAD.t + ((hi - t) / (hi - lo)) * (H - PAD.t - PAD.b)
  const step = (W - PAD.l - PAD.r) / 12
  const ticks = []
  for (let t = lo; t <= hi; t += 10) ticks.push(t)
  return (
    <div className="climate">
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Monthly mean daily minimum, mean and maximum temperature">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={PAD.l} x2={W - PAD.r} y1={y(t)} y2={y(t)} className={t === 0 ? 'zero' : 'grid'} />
            <text x={PAD.l - 4} y={y(t) + 3} textAnchor="end">{t}°</text>
          </g>
        ))}
        {c.monthly.map((m, i) => {
          const x = PAD.l + step * (i + 0.5)
          return (
            <g key={m.month} className="month">
              <title>{`${m.month}: ${m.mean_min_c.toFixed(1)} to ${m.mean_max_c.toFixed(1)} °C, mean ${m.mean_c.toFixed(1)} °C`}</title>
              <rect x={x - step / 2} y={PAD.t} width={step} height={H - PAD.t - PAD.b} className="hit" />
              <rect x={x - 3} y={y(m.mean_max_c)} width={6} height={Math.max(2, y(m.mean_min_c) - y(m.mean_max_c))} rx={3} className="range" />
              <circle cx={x} cy={y(m.mean_c)} r={2.2} className="mean" />
              <text x={x} y={H - 4} textAnchor="middle">{m.month[0]}</text>
            </g>
          )
        })}
      </svg>
      <p className="note">Bars: average daily low to high; dot: monthly mean. {c.station}.</p>
      <dl className="facts light">
        <dt>Heating degree days</dt><dd>{Math.round(c.heating_degree_days_18).toLocaleString('en-GB')} (18 °C base)</dd>
        <dt>Cooling degree days</dt><dd>{Math.round(c.cooling_degree_days_18).toLocaleString('en-GB')}</dd>
        <dt>Summer daily range</dt><dd>{c.summer_daily_range_k.toFixed(1)} K</dd>
        <dt>Cool summer nights</dt><dd>{Math.round(c.summer_cool_night_share * 100)}% of night hours below 20 °C</dd>
        <dt>Ventilation hours</dt><dd>{c.ventilation_hours.toLocaleString('en-GB')} a year ({Math.round(c.ventilation_share * 100)}%)</dd>
        <dt>Wind</dt><dd>summer from {c.wind_summer.prevailing}, winter from {c.wind_winter.prevailing}</dd>
      </dl>
      <details className="more">
        <summary>Table and source</summary>
        <table className="grid">
          <thead><tr><th /><th>low</th><th>mean</th><th>high</th></tr></thead>
          <tbody>{c.monthly.map((m) => <tr key={m.month}><td>{m.month}</td><td>{m.mean_min_c.toFixed(1)}</td><td>{m.mean_c.toFixed(1)}</td><td>{m.mean_max_c.toFixed(1)}</td></tr>)}</tbody>
        </table>
        <p className="note">{c.source.description} sha256 {c.source.sha256.slice(0, 12)}.</p>
      </details>
    </div>
  )
}
