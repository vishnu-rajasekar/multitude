// React wrapper for the Rhino-like viewport: toolbar, four views, command line and status bar.
import { useEffect, useRef, useState } from 'react'
import { Engine, type SceneData, type VMass } from './engine'
import './viewport.css'

interface Props {
  scene: SceneData
  masses: VMass[]
  /** Changes when a different option is loaded, so undo history starts again. */
  optionKey: string | null
  floorToFloor: number
  onCommit: (masses: VMass[], note: string) => void
  onSelect: (ids: string[]) => void
  selected: string[]
  engineRef?: (e: Engine | null) => void
  onUnknown?: (text: string, selected: string[]) => boolean
}

const TOOLS: [string, string, string][] = [
  ['Box', 'Box', 'Draw a box mass: two corners, then a height'],
  ['Mass', 'Outline', 'Draw any outline, then a height'],
  ['Copy', 'Copy', 'Copy the selection in place (then move it with the gumball)'],
  ['Delete', 'Delete', 'Delete the selection'],
  ['Lock', 'Lock', 'Lock the selection: it is kept when a recipe regenerates around it'],
  ['UnlockAll', 'Unlock', 'Unlock everything'],
  ['Undo', 'Undo', 'Undo (Ctrl+Z)'],
  ['Redo', 'Redo', 'Redo (Ctrl+Y)'],
  ['ZE', 'Zoom', 'Zoom extents'],
  ['4View', '4 views', 'Back to four views (or double-click a view title)'],
]

export function Viewport({ scene, masses, optionKey, floorToFloor, onCommit, onSelect, selected, engineRef, onUnknown }: Props) {
  const host = useRef<HTMLDivElement>(null)
  const eng = useRef<Engine | null>(null)
  const commit = useRef(onCommit)
  const sel = useRef(onSelect)
  const unknown = useRef(onUnknown)
  useEffect(() => { commit.current = onCommit; sel.current = onSelect; unknown.current = onUnknown }, [onCommit, onSelect, onUnknown])
  const [prompt, setPrompt] = useState('Command:')
  const [log, setLog] = useState<string[]>(['Right-drag to rotate (Perspective) or pan; wheel to zoom; type a command below.'])
  const [cursor, setCursor] = useState<[number, number, number] | null>(null)
  const [toggles, setToggles] = useState({ grid: true, ortho: false, osnap: true })
  const [text, setText] = useState('')

  useEffect(() => {
    if (!host.current) return
    const e = new Engine(host.current, {
      onSelect: (ids) => sel.current(ids),
      onCommit: (ms, note) => commit.current(ms, note),
      onPrompt: setPrompt,
      onLog: (t) => setLog((l) => [...l.slice(-40), t]),
      onCursor: (p) => setCursor(p ? [p.x, p.y, p.z] : null),
      onUnknown: (t, ids) => unknown.current?.(t, ids) ?? false,
    })
    eng.current = e
    engineRef?.(e)
    return () => { e.dispose(); eng.current = null; engineRef?.(null) }
  }, [engineRef])

  useEffect(() => { eng.current?.setScene(scene) }, [scene])
  useEffect(() => { eng.current?.setFloorHeight(floorToFloor) }, [floorToFloor])
  useEffect(() => { eng.current?.setMasses(masses, false) }, [masses])
  useEffect(() => { eng.current?.setMasses(eng.current.getMasses(), true) }, [optionKey])
  // Selection set from outside (the panel): pass it in only when it differs, so the engine's own
  // selection callback does not bounce back and forth.
  useEffect(() => {
    const e = eng.current
    const key = (ids: string[]) => [...ids].sort().join(',')
    if (e && key(e.getSelected()) !== key(selected)) e.select(selected)
  }, [selected])

  const run = (cmd: string) => {
    const e = eng.current
    if (!e) return
    e.run(cmd)
    setToggles({ grid: e.gridSnap, ortho: e.ortho, osnap: e.osnap })
  }

  return (
    <div className="vp">
      <div className="vp-tools">
        {TOOLS.map(([cmd, label, tip]) => <button key={cmd} type="button" title={tip} onClick={() => run(cmd)}>{label}</button>)}
      </div>
      <div className="vp-host" ref={host} />
      <div className="vp-cmdline">
        <div className="vp-log">{log.slice(-2).map((l, i) => <div key={i}>{l}</div>)}</div>
        <form onSubmit={(ev) => { ev.preventDefault(); run(text); setText('') }}>
          <label>{prompt}</label>
          <input className="vp-cmd" value={text} onChange={(ev) => setText(ev.target.value)} spellCheck={false}
            onKeyDown={(ev) => { if (ev.key === 'Escape') { eng.current?.cancel(); setText('') } }} placeholder="Box, Mass, Floors 6, Copy, Lock, Undo, or a verb: Notch NE 6 6 2, Carve S 4 2, Puncture..." />
        </form>
      </div>
      <div className="vp-status">
        <span>Meters</span>
        <span className="coords">{cursor ? `x ${cursor[0].toFixed(2)}  y ${cursor[1].toFixed(2)}  z ${cursor[2].toFixed(2)}` : ''}</span>
        <span className="spacer" />
        <button type="button" className={toggles.grid ? 'on' : ''} onClick={() => run('Grid')}>Grid Snap</button>
        <button type="button" className={toggles.ortho ? 'on' : ''} onClick={() => run('Ortho')}>Ortho</button>
        <button type="button" className={toggles.osnap ? 'on' : ''} onClick={() => run('Osnap')}>Osnap</button>
      </div>
    </div>
  )
}
