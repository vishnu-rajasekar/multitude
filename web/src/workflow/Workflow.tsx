// Macro workflow chart in the style of the Senseable City Lab org chart: dark ground, dark tiles,
// thin elbow connectors, colour by role. Layout is computed here (no chart library) so the
// positions are plain numbers we can test and the tiles stay real HTML text.
import { useState } from 'react'
import { LogoMark } from '../ui'
import { LOOPS, MODES, STAGES, STATUS_LABEL, type Stage, type Step } from './data'

const PAD = 40
const COL = 180
const GAP = 14
const ROOT_W = 300
const ROOT_H = 62
const ROOT_Y = 24
const BUS_Y = 116
const STAGE_Y = 140
const STAGE_H = 84
const STEP_Y0 = STAGE_Y + STAGE_H + 34
const STEP_H = 70
const STEP_GAP = 8
const R = 6 // corner radius of connectors

const WIDTH = PAD * 2 + STAGES.length * COL + (STAGES.length - 1) * GAP
const colX = (i: number) => PAD + i * (COL + GAP)
const stepY = (j: number) => STEP_Y0 + j * (STEP_H + STEP_GAP)
const colBottom = (s: Stage) => stepY(s.steps.length - 1) + STEP_H
const LOOP_Y0 = Math.max(...STAGES.map(colBottom)) + 34
const LOOP_STEP = 40
const HEIGHT = LOOP_Y0 + LOOPS.length * LOOP_STEP + 30

// Down from (x1, y1), across at y, down to (x2, y2), with rounded corners.
function elbow(x1: number, y1: number, x2: number, y2: number, y: number) {
  if (Math.abs(x1 - x2) < 1) return `M${x1},${y1} V${y2}`
  const s = x2 > x1 ? 1 : -1
  return `M${x1},${y1} V${y - R} Q${x1},${y} ${x1 + s * R},${y} H${x2 - s * R} Q${x2},${y} ${x2},${y + R} V${y2}`
}

// Down from a column bottom, across, and back up into another column bottom.
function loop(x1: number, y1: number, x2: number, y2: number, y: number) {
  const s = x2 > x1 ? 1 : -1
  return `M${x1},${y1} V${y - R} Q${x1},${y} ${x1 + s * R},${y} H${x2 - s * R} Q${x2},${y} ${x2},${y - R} V${y2 + 6}`
}

type Focus = { stage: Stage; step?: Step } | null

export function Workflow() {
  const [focus, setFocus] = useState<Focus>(null)
  const all = STAGES.flatMap((s) => s.steps)
  const count = (st: string) => all.filter((x) => x.status === st).length
  const cx = WIDTH / 2
  const index = Object.fromEntries(STAGES.map((s, i) => [s.id, i]))

  return (
    <div className="wf">
      <header className="wf-head">
        <div className="wf-brand">
          <span className="wf-logo"><LogoMark size={15} />multitude</span>
          <span className="wf-rule" />
          <span className="wf-title">workflow <em>october 2026</em></span>
        </div>
        <ul className="wf-legend">
          {Object.entries(MODES).map(([k, m]) => (
            <li key={k} style={{ color: m.color }} title={m.hint}>{m.label}</li>
          ))}
        </ul>
      </header>

      <p className="wf-intro">
        From a city lot and a brief to a building you can hand over. Each column is one page of the
        app, left to right. {count('built')} of {all.length} steps work now, {count('partial')} are
        partly there, {count('planned')} are planned.
        <span className="wf-key">
          <i className="dot built" /> working <i className="dot partial" /> partly <i className="dot planned" /> planned
        </span>
      </p>

      <div className="wf-scroll">
        <div className="wf-canvas" style={{ width: WIDTH, height: HEIGHT }}>
          <svg className="wf-lines" width={WIDTH} height={HEIGHT} aria-hidden>
            {STAGES.map((s, i) => (
              <path key={`r-${s.id}`} d={elbow(cx, ROOT_Y + ROOT_H, colX(i) + COL / 2, STAGE_Y, BUS_Y)} />
            ))}
            {STAGES.map((s, i) => (
              <path key={`s-${s.id}`} d={`M${colX(i) + COL / 2},${STAGE_Y + STAGE_H} V${STEP_Y0}`} />
            ))}
            {STAGES.slice(0, -1).map((s, i) => (
              <path key={`f-${s.id}`} className="flow" d={`M${colX(i) + COL},${STAGE_Y + STAGE_H / 2} h${GAP}`} />
            ))}
            {LOOPS.map((l, k) => {
              const a = STAGES[index[l.from]]
              const b = STAGES[index[l.to]]
              const y = LOOP_Y0 + k * LOOP_STEP
              const x1 = colX(index[l.from]) + COL / 2 + 10 * k
              const x2 = colX(index[l.to]) + COL / 2 + 10 * k
              return (
                <g key={`l-${k}`} className="loop">
                  <path d={loop(x1, colBottom(a), x2, colBottom(b), y)} />
                  <path className="head" d={`M${x2 - 4},${colBottom(b) + 12} L${x2},${colBottom(b) + 5} L${x2 + 4},${colBottom(b) + 12}`} />
                  {/* Label starts just right of the arrows, before the source line comes down. */}
                  <text x={colX(index[l.to]) + COL / 2 + 10 * (LOOPS.length - 1) + 12} y={y - 6}>{l.label}</text>
                </g>
              )
            })}
          </svg>

          <div className="wf-tile root" style={{ left: cx - ROOT_W / 2, top: ROOT_Y, width: ROOT_W, height: ROOT_H }}>
            <b>Lot + brief → building</b>
            <span>six pages, one study</span>
          </div>

          {STAGES.map((s, i) => (
            <div key={s.id}>
              <button
                className={`wf-tile stage${focus?.stage.id === s.id && !focus.step ? ' on' : ''}`}
                style={{ left: colX(i), top: STAGE_Y, width: COL, height: STAGE_H }}
                onMouseEnter={() => setFocus({ stage: s })}
                onFocus={() => setFocus({ stage: s })}
              >
                <small>{i + 1}</small>
                <b>{s.title}</b>
                <span>{s.question}</span>
              </button>
              {s.steps.map((st, j) => (
                <button
                  key={st.id}
                  className={`wf-tile step ${st.status}${focus?.step?.id === st.id ? ' on' : ''}`}
                  style={{ left: colX(i), top: stepY(j), width: COL, height: STEP_H, color: MODES[st.mode].color }}
                  onMouseEnter={() => setFocus({ stage: s, step: st })}
                  onFocus={() => setFocus({ stage: s, step: st })}
                >
                  <i className={`dot ${st.status}`} />
                  {st.label}
                </button>
              ))}
            </div>
          ))}
        </div>
      </div>

      <aside className="wf-detail" aria-live="polite">
        {!focus && <p>Hover a tile to see what the step does and what exists today.</p>}
        {focus && !focus.step && (
          <>
            <h2>{focus.stage.title} <span>{focus.stage.question}</span></h2>
            <p>Passes on: <b>{focus.stage.output}</b></p>
            <p>
              {focus.stage.steps.filter((x) => x.status === 'built').length} of {focus.stage.steps.length} steps
              working.
            </p>
          </>
        )}
        {focus?.step && (
          <>
            <h2 style={{ color: MODES[focus.step.mode].color }}>{focus.step.label}</h2>
            <p className="meta">
              {focus.stage.title} · {MODES[focus.step.mode].label} · {STATUS_LABEL[focus.step.status]}
            </p>
            <p>{focus.step.detail}</p>
            {focus.step.today && <p className="today">Today: {focus.step.today}</p>}
          </>
        )}
      </aside>
    </div>
  )
}
