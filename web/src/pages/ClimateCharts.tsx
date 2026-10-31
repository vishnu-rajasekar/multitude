// The climate board: sun path, wind rose, the year hour by hour, and the psychrometric chart.
// All from one weather file. Colours follow a chart's job: temperature diverges around the comfortable
// band (blue for cold, red for hot, grey in between); everything else is one blue, light to dark.
import { useEffect, useMemo, useRef, useState } from 'react'
import type { ClimateCharts as Data } from '../api'
import { Seg } from '../ui'

// Diverging temperature scale, stepped so that the band in the middle reads as "nothing to do".
const TEMP: [number, string, string][] = [
  [-Infinity, '#0d366b', 'below 0'],
  [0, '#256abf', '0 to 10'],
  [10, '#86b6ef', '10 to 18'],
  [18, 'var(--chart-mid)', '18 to 26'],
  [26, '#ec9a8f', '26 to 32'],
  [32, '#c8322f', 'above 32'],
]
const tempBin = (t: number) => { let k = 0; for (let i = 0; i < TEMP.length; i++) if (t >= TEMP[i][0]) k = i; return k }
const WIND = ['#cde2fb', '#86b6ef', '#3987e5', '#1c5cab', '#0d366b']
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const MONTH_START = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]

function Legend({ items }: { items: [string, string][] }) {
  return <div className="chart-legend">{items.map(([c, l]) => <span key={l}><i style={{ background: c }} />{l}</span>)}</div>
}

/** Sun path in stereographic projection: north at the top, as a designer reads a plan. */
export function SunPath({ d }: { d: Data }) {
  const S = 420, C = S / 2, R = C - 26
  const [hover, setHover] = useState<{ x: number; y: number; h: number[] } | null>(null)
  const xy = (az: number, alt: number): [number, number] => {
    const r = R * Math.tan(((90 - alt) * Math.PI) / 360)
    const a = (az * Math.PI) / 180
    return [C + r * Math.sin(a), C - r * Math.cos(a)]
  }
  const dots = useMemo(() => {
    const paths: string[] = TEMP.map(() => '')
    const pts = d.sun_hours.map((h) => { const [x, y] = xy(h[0], h[1]); return { x, y, h } })
    for (const p of pts) paths[tempBin(p.h[2])] += `M${p.x.toFixed(1)} ${p.y.toFixed(1)}h0`
    return { paths, pts }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [d])
  const line = (ps: number[][]) => {
    let out = ''; let pen = false
    for (const [az, alt] of ps) {
      if (alt < 0) { pen = false; continue }
      const [x, y] = xy(az, alt); out += `${pen ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`; pen = true
    }
    return out
  }
  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const b = e.currentTarget.getBoundingClientRect()
    const mx = ((e.clientX - b.left) / b.width) * S, my = ((e.clientY - b.top) / b.height) * S
    let best = null; let dist = 14 * 14
    for (const p of dots.pts) {
      const q = (p.x - mx) ** 2 + (p.y - my) ** 2
      if (q < dist) { dist = q; best = p }
    }
    setHover(best ? { x: best.x, y: best.y, h: best.h } : null)
  }
  return (
    <figure className="chart" data-chart="sun-path">
      <figcaption><b>Sun path</b><span>Every daylight hour of the year, coloured by outdoor temperature. Local standard time.</span></figcaption>
      <svg viewBox={`0 0 ${S} ${S}`} width="100%" role="img" onMouseMove={onMove} onMouseLeave={() => setHover(null)}
        aria-label="Sun path diagram for the site, with each daylight hour coloured by outdoor temperature">
        {[0, 15, 30, 45, 60, 75].map((alt) => {
          const r = R * Math.tan(((90 - alt) * Math.PI) / 360)
          return <g key={alt}><circle cx={C} cy={C} r={r} className={alt === 0 ? 'axis' : 'grid'} />{alt ? <text x={C + 3} y={C - r - 2}>{alt}°</text> : null}</g>
        })}
        {[0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330].map((az) => { const [x, y] = xy(az, 0); return <line key={az} x1={C} y1={C} x2={x} y2={y} className="grid" /> })}
        {([['N', 0], ['E', 90], ['S', 180], ['W', 270]] as [string, number][]).map(([l, az]) => {
          const a = (az * Math.PI) / 180
          return <text key={l} x={C + (R + 13) * Math.sin(a)} y={C - (R + 13) * Math.cos(a) + 4} textAnchor="middle" className="strong">{l}</text>
        })}
        {dots.paths.map((p, i) => <path key={i} d={p} stroke={TEMP[i][1]} strokeWidth={4.2} strokeLinecap="round" fill="none" />)}
        {d.analemmas.map((a) => <path key={a.hour} d={line(a.points)} className="analemma" />)}
        {d.arcs.filter((a) => ['Jun', 'Mar', 'Dec'].includes(a.month)).map((a) => <path key={a.month} d={line(a.points)} className="arc" />)}
        {d.analemmas.map((a) => {
          const top = a.points.reduce((m, p) => (p[1] > m[1] ? p : m), a.points[0])
          if (top[1] < 2) return null
          const [x, y] = xy(top[0], top[1])
          return <text key={a.hour} x={x} y={y - 4} textAnchor="middle" className="hour">{a.hour}</text>
        })}
        {d.arcs.filter((a) => ['Jun', 'Mar', 'Dec'].includes(a.month)).map((a) => {
          // Labelled towards the east end of each arc, clear of the noon hour labels.
          const at = a.points[Math.floor(a.points.length * 0.18)]
          const [x, y] = xy(at[0], at[1])
          return <text key={a.month} x={x + 6} y={y + 3} className="strong arc-label">21 {a.month}</text>
        })}
        {hover ? <circle cx={hover.x} cy={hover.y} r={5} className="hover-dot" /> : null}
      </svg>
      <div className="chart-readout">{hover
        ? `${hover.h[4]} ${MONTHS[hover.h[3] - 1]}, ${hover.h[5] - 1}:30. Sun ${hover.h[1]}° up, ${hover.h[0]}° from north. ${hover.h[2]} °C, ${hover.h[6]} W/m² on the ground.`
        : 'Point at a dot to read that hour.'}</div>
      <Legend items={TEMP.map(([, c, l]) => [c, `${l} °C`])} />
    </figure>
  )
}

export function WindRose({ d }: { d: Data }) {
  const [season, setSeason] = useState<'year' | 'summer' | 'winter'>('year')
  const S = 300, C = S / 2, R = C - 22
  const w = d.wind[season]
  const totals = w.sectors.map((s) => s.reduce((a, b) => a + b, 0))
  const top = Math.max(...totals) || 1
  const scale = Math.ceil(((top / w.hours) * 100) / 5) * 5
  const rOf = (count: number) => (R * (count / w.hours) * 100) / scale
  const edges = d.wind.speed_edges
  const labels = edges.slice(0, -1).map((e, i) => (i === edges.length - 2 ? `over ${e} m/s` : `${e} to ${edges[i + 1]}`))
  const wedge = (i: number, r0: number, r1: number) => {
    const c = (i * 22.5 * Math.PI) / 180, h = (9 * Math.PI) / 180
    const p = (r: number, a: number) => `${(C + r * Math.sin(a)).toFixed(1)} ${(C - r * Math.cos(a)).toFixed(1)}`
    return `M${p(r0, c - h)}L${p(r1, c - h)}A${r1} ${r1} 0 0 1 ${p(r1, c + h)}L${p(r0, c + h)}A${r0} ${r0} 0 0 0 ${p(r0, c - h)}Z`
  }
  const most = totals.indexOf(top)
  return (
    <figure className="chart" data-chart="wind-rose">
      <figcaption><b>Wind rose</b><span>Where the wind comes from, as a share of {season === 'year' ? 'the year' : `${season} hours`}.</span></figcaption>
      <div className="chart-filter"><Seg value={season} options={[['year', 'Year'], ['summer', 'Jun to Aug'], ['winter', 'Dec to Feb']]} onChange={setSeason} /></div>
      <svg viewBox={`0 0 ${S} ${S}`} width="100%" role="img" aria-label={`Wind rose: most often from ${d.wind.sectors[most]}`}>
        {[0.25, 0.5, 0.75, 1].map((f) => <g key={f}><circle cx={C} cy={C} r={R * f} className={f === 1 ? 'axis' : 'grid'} /><text x={C + 3} y={C - R * f + 10}>{Math.round(scale * f)}%</text></g>)}
        {w.sectors.map((s, i) => {
          let run = 0
          return (
            <g key={i}>
              <title>{`From ${d.wind.sectors[i]}: ${((totals[i] / w.hours) * 100).toFixed(1)}% of hours`}</title>
              {s.map((n, b) => { const r0 = rOf(run); run += n; return n ? <path key={b} d={wedge(i, r0, rOf(run))} fill={WIND[b]} /> : null })}
            </g>
          )
        })}
        {([['N', 0], ['E', 90], ['S', 180], ['W', 270]] as [string, number][]).map(([l, az]) => {
          const a = (az * Math.PI) / 180
          return <text key={l} x={C + (R + 12) * Math.sin(a)} y={C - (R + 12) * Math.cos(a) + 4} textAnchor="middle" className="strong">{l}</text>
        })}
      </svg>
      <div className="chart-readout">Most often from {d.wind.sectors[most]}, {((top / w.hours) * 100).toFixed(0)}% of hours. Calm {((w.calm / w.hours) * 100).toFixed(0)}%.</div>
      <Legend items={labels.map((l, i) => [WIND[i], l])} />
    </figure>
  )
}

type YearKey = 'temperature_c' | 'utci_shade_c' | 'humidity_pct' | 'solar_w_m2' | 'wind_ms'
const YEAR: Record<YearKey, { label: string; unit: string; lo: number; hi: number; mid?: [number, number]; note: string }> = {
  temperature_c: { label: 'Temperature', unit: '°C', lo: -15, hi: 36, mid: [18, 26], note: 'Outdoor air. Grey is 18 to 26 °C.' },
  utci_shade_c: { label: 'Comfort outdoors', unit: '°C UTCI', lo: -25, hi: 40, mid: [9, 26], note: 'How the air, wind and humidity feel in the shade (Universal Thermal Climate Index). Grey is 9 to 26 °C, no thermal stress.' },
  humidity_pct: { label: 'Humidity', unit: '%', lo: 20, hi: 100, note: 'Relative humidity.' },
  solar_w_m2: { label: 'Sun', unit: 'W/m²', lo: 0, hi: 900, note: 'Global horizontal radiation.' },
  wind_ms: { label: 'Wind', unit: 'm/s', lo: 0, hi: 12, note: 'Wind speed at 10 m.' },
}
const BLUE = [[205, 226, 251], [134, 182, 239], [57, 135, 229], [28, 92, 171], [13, 54, 107]]
const RED = [[236, 154, 143], [200, 50, 47], [120, 20, 20]]
function ramp(stops: number[][], f: number): [number, number, number] {
  const x = Math.max(0, Math.min(1, f)) * (stops.length - 1)
  const i = Math.min(stops.length - 2, Math.floor(x)); const t = x - i
  return stops[i].map((v, k) => v + (stops[i + 1][k] - v) * t) as [number, number, number]
}

/** Each column a day, each row an hour: the shape of a year at a glance. */
export function YearMap({ d }: { d: Data }) {
  const [key, setKey] = useState<YearKey>('temperature_c')
  const ref = useRef<HTMLCanvasElement>(null)
  const [hover, setHover] = useState<string | null>(null)
  const spec = YEAR[key]
  const values = d.year[key]
  const colour = useMemo(() => {
    const dark = document.documentElement.dataset.theme !== 'light'
    const midC: [number, number, number] = dark ? [64, 64, 70] : [228, 228, 232]
    return (v: number): [number, number, number] => {
      if (spec.mid) {
        const [a, b] = spec.mid
        if (v >= a && v <= b) return midC
        if (v < a) return ramp(BLUE.slice().reverse(), (v - spec.lo) / (a - spec.lo))
        return ramp(RED, (v - b) / (spec.hi - b))
      }
      return ramp(BLUE, (v - spec.lo) / (spec.hi - spec.lo))
    }
  }, [spec])
  useEffect(() => {
    const c = ref.current
    if (!c) return
    const g = c.getContext('2d')
    if (!g) return
    const img = g.createImageData(365, 24)
    values.forEach((v, i) => {
      const day = Math.floor(i / 24), hour = i % 24
      const [r, gg, b] = colour(v)
      const p = (hour * 365 + day) * 4
      img.data[p] = r; img.data[p + 1] = gg; img.data[p + 2] = b; img.data[p + 3] = 255
    })
    g.putImageData(img, 0, 0)
  }, [values, colour])
  const onMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const b = e.currentTarget.getBoundingClientRect()
    const day = Math.min(364, Math.floor(((e.clientX - b.left) / b.width) * 365))
    const hour = Math.min(23, Math.floor(((e.clientY - b.top) / b.height) * 24))
    let m = 11
    while (m > 0 && MONTH_START[m] > day) m--
    setHover(`${day - MONTH_START[m] + 1} ${MONTHS[m]}, ${hour}:00 to ${hour + 1}:00: ${values[day * 24 + hour]} ${spec.unit}`)
  }
  const legend: [string, string][] = spec.mid
    ? [[`rgb(${ramp(BLUE.slice().reverse(), 0).join(',')})`, `${spec.lo} ${spec.unit}`], ['var(--chart-mid)', `${spec.mid[0]} to ${spec.mid[1]}`], [`rgb(${ramp(RED, 1).join(',')})`, `${spec.hi}`]]
    : [[`rgb(${ramp(BLUE, 0).join(',')})`, `${spec.lo} ${spec.unit}`], [`rgb(${ramp(BLUE, 1).join(',')})`, `${spec.hi}`]]
  return (
    <figure className="chart wide" data-chart="year">
      <figcaption><b>The year, hour by hour</b><span>{spec.note}</span></figcaption>
      <div className="chart-filter"><Seg value={key} options={(Object.keys(YEAR) as YearKey[]).map((k) => [k, YEAR[k].label])} onChange={setKey} /></div>
      <div className="year-plot">
        <div className="year-hours"><span>0</span><span>6</span><span>12</span><span>18</span><span>24</span></div>
        <div className="year-body">
          <canvas ref={ref} width={365} height={24} role="img" aria-label={`${spec.label} for each hour of each day`} onMouseMove={onMove} onMouseLeave={() => setHover(null)} />
          <div className="year-months">{MONTHS.map((m, i) => <span key={m} style={{ left: `${(MONTH_START[i] / 365) * 100}%` }}>{m}</span>)}</div>
        </div>
      </div>
      <div className="chart-readout">{hover ?? 'Point at the chart to read that hour.'}</div>
      <Legend items={legend} />
    </figure>
  )
}

/** Temperature against moisture: when comfort needs heat, shade, air movement or drying. */
export function Psychro({ d }: { d: Data }) {
  const W = 460, H = 280, L = 34, Rt = 30, T = 8, B = 26
  const tMin = -20, tMax = 40, wMax = 24
  const x = (t: number) => L + ((t - tMin) / (tMax - tMin)) * (W - L - Rt)
  const y = (w: number) => H - B - (w / wMax) * (H - T - B)
  const inZone = (poly: number[][], px: number, py: number) => {
    let c = false
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const [xi, yi] = poly[i], [xj, yj] = poly[j]
      if ((yi > py) !== (yj > py) && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi) c = !c
    }
    return c
  }
  const dots = useMemo(() => d.psychro.points.map(([t, w]) => `M${x(t).toFixed(1)} ${y(w).toFixed(1)}h0`).join(''),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [d])
  const zones = d.psychro.zones
  const share = useMemo(() => {
    const pts = d.psychro.points
    const n = pts.filter(([t, w]) => inZone(zones.summer.polygon, t, w) || inZone(zones.winter.polygon, t, w)).length
    return n / pts.length
  }, [d, zones])
  const poly = (ps: number[][]) => ps.map(([t, w], i) => `${i ? 'L' : 'M'}${x(t).toFixed(1)} ${y(Math.min(w, wMax)).toFixed(1)}`).join('') + 'Z'
  return (
    <figure className="chart wide" data-chart="psychro">
      <figcaption><b>Psychrometric chart</b><span>Each dot is an hour of the year. An outline marks the temperature and humidity people find comfortable indoors, in light or warm clothes.</span></figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`Psychrometric chart: ${Math.round(share * 100)} percent of hours fall in a comfort zone`}>
        <defs><clipPath id="psy"><rect x={L} y={T} width={W - L - Rt} height={H - T - B} /></clipPath></defs>
        {[-20, -10, 0, 10, 20, 30, 40].map((t) => <g key={t}><line x1={x(t)} x2={x(t)} y1={T} y2={H - B} className="grid" /><text x={x(t)} y={H - B + 13} textAnchor="middle">{t}</text></g>)}
        {[0, 6, 12, 18, 24].map((w) => <g key={w}><line x1={L} x2={W - Rt} y1={y(w)} y2={y(w)} className={w === 0 ? 'axis' : 'grid'} /><text x={L - 5} y={y(w) + 3} textAnchor="end">{w}</text></g>)}
        <g clipPath="url(#psy)">
          {d.psychro.rh_lines.map((l) => <path key={l.rh} d={l.points.map(([t, w], i) => `${i ? 'L' : 'M'}${x(t).toFixed(1)} ${y(w).toFixed(1)}`).join('')} className={l.rh === 100 ? 'rh sat' : 'rh'} />)}
          <path d={dots} stroke="#3987e5" strokeOpacity={0.55} strokeWidth={2.4} strokeLinecap="round" fill="none" />
          <path d={poly(zones.winter.polygon)} className="zone" />
          <path d={poly(zones.summer.polygon)} className="zone" />
        </g>
        <text x={x(zones.winter.polygon[0][0]) - 4} y={y(1.1)} textAnchor="end" className="strong">Winter clothes</text>
        <text x={x(zones.summer.polygon[zones.summer.polygon.length - 1][0]) + 4} y={y(1.1)} className="strong">Summer</text>
        <text x={(L + W - Rt) / 2} y={H - 1} textAnchor="middle">Air temperature, °C</text>
        <text x={L + 3} y={T + 9}>g of water per kg of air</text>
      </svg>
      <div className="chart-readout">{Math.round(share * 100)}% of the year's outdoor hours fall inside those outlines. This describes the weather, not a building.</div>
      <p className="note">Zones are PMV −0.5 to +0.5 from {d.psychro.tool}. {d.psychro.settings}. Curves are 20 to 100% relative humidity.</p>
    </figure>
  )
}

export function ClimateBoard({ d, source }: { d: Data | null; source?: string }) {
  if (!d) return <div className="climate-board"><p className="note">Reading the weather file…</p></div>
  return (
    <div className="climate-board">
      <div className="climate-head"><h1>Climate of the site</h1><p className="lead">{d.station}, typical year. Sun worked out for this lot ({d.lat.toFixed(2)}, {d.lon.toFixed(2)}). {source}</p></div>
      <SunPath d={d} />
      <WindRose d={d} />
      <YearMap d={d} />
      <Psychro d={d} />
    </div>
  )
}
