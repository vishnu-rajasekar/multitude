// The modelling surface: tool rail, views, command line and status bar around the engine.
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { VerbSpec } from '../api'
import type { Edit } from '../contract/types'
import { useStored } from '../ui'
import { Engine, type EngineState, type PromptView, type SceneData, type SnapName, type Theme, type VCurve, type ViewKind, type VMass } from './engine'
import './viewport.css'

interface Props {
  scene: SceneData
  masses: VMass[]
  curves: VCurve[]
  floorToFloor: number
  theme: Theme
  verbs: VerbSpec[]
  selected: string[]
  hud?: ReactNode
  onEdit: (e: Edit, done?: (accepted: boolean) => void) => void
  onSelect: (ids: string[]) => void
  onLock: (ids: string[] | 'all', locked: boolean) => void
  onUndo: () => void
  onRedo: () => void
  onLive: (m: VMass[] | null) => void
  previewVerb: (verb: string, targets: string[], params: Record<string, number | string>) => Promise<VMass[] | null>
  previewEdit: (e: Edit) => Promise<VMass[] | null>
  undoState: { past: number; future: number }
  engineRef?: (e: Engine | null) => void
}

const I = (d: string) => <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden><path d={d} /></svg>
const TOOLS: [string, string, string][] = [
  ['Line', 'Line: a curve between two points', 'M3 17L17 3 M3 17h0 M17 3h0'],
  ['Polyline', 'Polyline: a curve through points; Enter ends it, Close closes it', 'M3 16l4-11 6 3 4 8'],
  ['Rectangle', 'Rectangle: a closed curve from two corners', 'M3 5h14v10H3z'],
  ['Circle', 'Circle: a closed curve from a centre and a radius', 'M10 3a7 7 0 1 0 0 14a7 7 0 1 0 0-14z'],
  ['ExtrudeCrv', 'ExtrudeCrv: push closed curves up into masses', 'M3 14h10l4-3H7z M3 14V7 M13 14V7 M17 11V4 M3 7h10l4-3H7z'],
  ['Box', 'Box: two corners, then a height', 'M3 7l7-4 7 4v7l-7 4-7-4z M3 7l7 4 7-4 M10 11v7'],
  ['', '', ''],
  ['Move', 'Move: from a point to a point', 'M10 2v16 M2 10h16 M10 2l-2 3h4z M10 18l-2-3h4z M2 10l3-2v4z M18 10l-3-2v4z'],
  ['Copy', 'Copy: from a point to as many points as you like', 'M3 3h10v10H3z M7 7h10v10H7z'],
  ['Rotate', 'Rotate: centre, then an angle or two points', 'M16 6a7 7 0 1 0 1 6 M16 2v4h-4'],
  ['Scale', 'Scale: plan scale about a point', 'M3 8V3h5 M3 3l6 6 M11 11h6v6h-6z'],
  ['Mirror', 'Mirror: about a line in plan', 'M10 2v16 M8 5L3 15h5z M12 5l5 10h-5z'],
  ['Array', 'Array: copies in rows along x, y and up', 'M2 12h4v6H2z M8 12h4v6H8z M14 12h4v6h-4z M2 3h4v6H2z M8 3h4v6H8z M14 3h4v6h-4z'],
  ['', '', ''],
  ['Twist', 'Twist: turn objects about an axis, more toward its end', 'M6 18h8 M6 2h8 M6 18C6 12 14 8 14 2 M14 18C14 12 6 8 6 2'],
  ['Bend', 'Bend: curve objects along a spine through a point', 'M3 17C3 9 9 3 17 3 M7 17C7 11 11 7 17 7'],
  ['Taper', 'Taper: narrow or widen objects along an axis', 'M3 18h14L13 2H7z'],
  ['Shear', 'Shear: slant objects along a line', 'M3 18h9l5-16H8z'],
  ['', '', ''],
  ['PushWall', 'PushWall: pick one wall or roof, then push or pull it (or Ctrl+Shift+click it)', 'M4 4h6v12H4z M10 10h7 M14 7l3 3-3 3'],
  ['BooleanUnion', 'BooleanUnion: join touching masses into one', 'M3 3h11v5h3v9H6v-3H3z'],
  ['BooleanDifference', 'BooleanDifference: cut masses out of others', 'M3 3h11v11H3z M8 8h9v9H8z'],
  ['BooleanSplit', 'BooleanSplit: split masses where others cross them, keeping both parts', 'M3 3h11v11H3z M8 8h9v9H8z M8 8h6v6H8z'],
  ['Delete', 'Delete the selection', 'M5 5l10 10 M15 5L5 15'],
  ['Lock', 'Lock the selection: rebuilds keep it exactly as it is', 'M5 9h10v8H5z M7 9V6a3 3 0 0 1 6 0v3'],
]
const VERB_ICON: Record<string, string> = {
  extrude: 'M3 3h14v9H3z M7 12h6v6H7z', merge: 'M2 5h9v8H2z M9 8h9v8H9z', lift: 'M2 3h16v7H2z M7 10h6v8H7z',
  shift: 'M2 5h8v9H2z M10 8h8v9h-8z', rotate: 'M5 5h11v8H5z M6 15l9-11 4 3-9 11z', notch: 'M3 3h9v6h5v8H3z',
  carve: 'M3 8h6V3h8v14H3z', puncture: 'M3 3h14v14H3z M8 8h4v4H8z', taper: 'M2 18h16v-4h-3v-4h-3V6H9V3H6v15', array: 'M2 6h4v9H2z M8 6h4v9H8z M14 6h4v9h-4z',
}
const BOOK_DEFORM = TOOLS.filter(([cmd]) => cmd === 'Bend' || cmd === 'Twist')
const GRID_SIZES = [0.25, 0.5, 1, 1.5, 3, 5]
const SNAPS: SnapName[] = ['End', 'Mid', 'Cen', 'Quad', 'Vertex', 'Int', 'Perp', 'Near']
const TABS: [ViewKind | null, string][] = [[null, '4 views'], ['perspective', 'Perspective'], ['top', 'Top'], ['front', 'Front'], ['right', 'Right']]

const SHOWN_ROWS = 8

export function Viewport({ scene, masses, curves, floorToFloor, theme, verbs, selected, hud, onEdit, onSelect, onLock, onUndo, onRedo, onLive, previewVerb, previewEdit, undoState, engineRef }: Props) {
  const host = useRef<HTMLDivElement>(null)
  const eng = useRef<Engine | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const handlers = useRef({ onEdit, onSelect, onLock, onUndo, onRedo, onLive, previewVerb, previewEdit })
  useEffect(() => { handlers.current = { onEdit, onSelect, onLock, onUndo, onRedo, onLive, previewVerb, previewEdit } })
  const [prompt, setPrompt] = useState<PromptView>({ text: 'Command', options: [], active: false })
  const [log, setLog] = useState<string[]>(['Type a command, or start typing anywhere. Enter or right-click repeats the last one.'])
  const [cursor, setCursor] = useState<[number, number, number] | null>(null)
  const [state, setState] = useState<EngineState>({ grid: true, ortho: false, osnap: true, snaps: ['End', 'Mid', 'Cen', 'Int'], snapSize: 1, cplane: 'lot', plane: 'Lot Top', planar: false, maxed: null, walls: false })
  const [text, setText] = useState('')
  const [pick, setPick] = useState(0)
  const [past, setPast] = useState<string[]>([])
  const [pastAt, setPastAt] = useState(-1)
  const [logOpen, setLogOpen] = useStored('vp:log', false)
  const [railOpen, setRailOpen] = useStored('vp:rail', true)
  const [verbsOpen, setVerbsOpen] = useStored('vp:verbs-flyout', false)
  const [gridMenu, setGridMenu] = useState(false)

  useEffect(() => {
    if (!host.current) return
    const e = new Engine(host.current, {
      onSelect: (ids) => handlers.current.onSelect(ids),
      onEdit: (x, done) => handlers.current.onEdit(x, done),
      onLock: (ids, l) => handlers.current.onLock(ids, l),
      onUndo: () => handlers.current.onUndo(),
      onRedo: () => handlers.current.onRedo(),
      onLive: (m) => handlers.current.onLive(m),
      previewVerb: (v, t, p) => handlers.current.previewVerb(v, t, p),
      previewEdit: (e) => handlers.current.previewEdit(e),
      onPrompt: setPrompt,
      onLog: (t) => setLog((l) => [...l.slice(-80), t]),
      onCursor: setCursor,
      onState: setState,
    }, theme)
    eng.current = e
    engineRef?.(e)
    return () => { e.dispose(); eng.current = null; engineRef?.(null) }
    // The engine lives as long as the viewport; theme and data reach it through the effects below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => { eng.current?.setTheme(theme) }, [theme])
  useEffect(() => { eng.current?.setScene(scene) }, [scene])
  useEffect(() => { eng.current?.setFloorHeight(floorToFloor) }, [floorToFloor])
  useEffect(() => { eng.current?.setVerbs(verbs) }, [verbs])
  useEffect(() => { eng.current?.setMasses(masses) }, [masses])
  useEffect(() => { eng.current?.setCurves(curves) }, [curves])
  // Selection set from outside (the panel): pass it in only when it differs, so the engine's own
  // selection callback does not bounce back and forth.
  useEffect(() => {
    const e = eng.current
    const key = (ids: string[]) => [...ids].sort().join(',')
    if (e && key(e.getSelected()) !== key(selected)) e.select(selected)
  }, [selected])

  // Commands that start with what was typed, then any that contain it.
  const names = useMemo(() => (text ? eng.current?.commandNames() ?? [] : []), [text, verbs])
  const matches = useMemo(() => {
    const t = text.trim().toLowerCase()
    if (!t || prompt.active || t.includes(' ')) return []
    return [...names.filter(([n]) => n.toLowerCase().startsWith(t)), ...names.filter(([n]) => !n.toLowerCase().startsWith(t) && n.toLowerCase().includes(t))].slice(0, SHOWN_ROWS)
  }, [text, names, prompt.active])

  const run = useCallback((cmd: string) => {
    if (cmd.trim() && !eng.current) return
    eng.current?.run(cmd)
    if (cmd.trim()) { setPast((p) => [...p.filter((x) => x !== cmd), cmd].slice(-60)); setPastAt(-1) }
  }, [])

  const submit = () => {
    const t = text.trim()
    const exact = matches.some(([n]) => n.toLowerCase() === t.toLowerCase())
    const chosen = !exact && matches.length ? matches[Math.min(pick, matches.length - 1)][0] : t
    run(chosen)
    setText('')
    setPick(0)
  }

  // Rhino habit: start typing anywhere and it lands in the command line. Enter or Space with
  // nothing typed repeats the last command.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement
      if (t && ['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON'].includes(t.tagName) && t !== document.body) {
        if (t.tagName !== 'BUTTON') return
        if (e.key === ' ' || e.key === 'Enter') return
      }
      if (e.ctrlKey || e.metaKey || e.altKey) return
      if (e.key === 'F2') { e.preventDefault(); setLogOpen((v) => !v); return }
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); eng.current?.run(''); return }
      if (e.key.length === 1) input.current?.focus()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [setLogOpen])

  const keyDown = (ev: React.KeyboardEvent<HTMLInputElement>) => {
    if (ev.key === 'Escape') { eng.current?.cancel(); setText(''); setPick(0); ev.currentTarget.blur(); return }
    if (ev.key === 'Tab') {
      ev.preventDefault()
      if (matches.length) { setText(matches[Math.min(pick, matches.length - 1)][0]); setPick(0) }
      return
    }
    if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
      ev.preventDefault()
      const down = ev.key === 'ArrowDown'
      if (matches.length) { setPick((p) => (p + (down ? 1 : matches.length - 1)) % matches.length); return }
      if (!past.length) return
      const at = pastAt < 0 ? (down ? -1 : past.length - 1) : pastAt + (down ? 1 : -1)
      if (at < 0 || at >= past.length) { setPastAt(-1); setText(''); return }
      setPastAt(at)
      setText(past[at])
      return
    }
    if (ev.key === ' ') {
      // Space is Enter, as in Rhino. A verb then asks for its values one by one, so typing
      // "Notch NE 6 6 2" still works; a line pasted in whole runs at once.
      const t = text.trim()
      if (!t || prompt.active || matches.length || names.some(([n]) => n.toLowerCase() === t.toLowerCase())) {
        ev.preventDefault()
        submit()
      }
    }
  }

  const tool = ([cmd, tip, icon]: [string, string, string], i: number) => (cmd
    ? <button key={cmd} type="button" title={tip} aria-label={cmd} onClick={() => run(cmd)}>{I(icon)}</button>
    : <span key={`gap${i}`} className="vp-gap" />)

  return (
    <div className="vp">
      {railOpen ? (
        <div className="vp-rail" role="toolbar" aria-label="Modelling tools">
          <button type="button" className="vp-fold" title="Hide the tools" aria-label="Hide the tools" onClick={() => setRailOpen(false)}>‹</button>
          {TOOLS.map(tool)}
          <span className="vp-gap" />
          <button type="button" className={verbsOpen ? 'on' : ''} title="Spatial verbs" aria-label="Spatial verbs" onClick={() => setVerbsOpen(!verbsOpen)}>{I('M3 17l4-6 3 3 3-5 4 8z M6 3h8')}</button>
          <span className="spacer" />
          <button type="button" title={prompt.active ? 'Undo the last input of this command (Ctrl+Z)' : 'Undo (Ctrl+Z)'} aria-label="Undo"
            disabled={!undoState.past && !prompt.active} onClick={() => { if (!eng.current?.undoInCommand()) onUndo() }}>{I('M7 5L3 9l4 4 M3 9h9a4 4 0 0 1 0 8H8')}</button>
          <button type="button" title="Redo (Ctrl+Y)" aria-label="Redo" disabled={!undoState.future || prompt.active} onClick={onRedo}>{I('M13 5l4 4-4 4 M17 9H8a4 4 0 0 0 0 8h4')}</button>
        </div>
      ) : <button type="button" className="vp-unfold" title="Show the tools" aria-label="Show the tools" onClick={() => setRailOpen(true)}>›</button>}
      {railOpen ? (
        <div className={`vp-verbs ${verbsOpen ? 'open' : ''}`} role="toolbar" aria-label="Spatial verbs" aria-hidden={!verbsOpen} inert={!verbsOpen}>
          <div className="vp-verbs-head"><small>Verbs</small><button type="button" className="vp-fold" title="Hide the verbs" aria-label="Hide the verbs" onClick={() => setVerbsOpen(false)}>‹</button></div>
          {verbs.map((v) => (
            <button key={v.name} type="button" title={`${v.name}: ${v.summary}`} onClick={() => run(v.name)}>
              {I(VERB_ICON[v.name] ?? '')}<span>{v.name}</span>
            </button>
          ))}
          {/* The book's Bend and Twist need sloped solids, so for now they run Rhino's commands.
              Step 3 of v1.0.1 turns them into verbs of their own. */}
          {BOOK_DEFORM.map(([cmd, tip, icon]) => (
            <button key={cmd} type="button" title={tip} onClick={() => run(cmd)}>
              {I(icon)}<span>{cmd.toLowerCase()}</span>
            </button>
          ))}
        </div>
      ) : null}
      <div className="vp-main">
        <div className="vp-bar">
          <div className="vp-tabs">
            {TABS.map(([k, l]) => <button key={l} type="button" className={state.maxed === k ? 'on' : ''} onClick={() => eng.current?.setMax(k)}>{l}</button>)}
          </div>
          {hud ? <div className="vp-hud">{hud}</div> : null}
        </div>
        <div className="vp-host" ref={host} />
        <div className="vp-command">
          {matches.length ? (
            <ul className="vp-complete" role="listbox" aria-label="Matching commands">
              {matches.map(([n, hint], i) => (
                <li key={n} role="option" aria-selected={i === pick} className={i === pick ? 'on' : ''}
                  onMouseDown={(ev) => { ev.preventDefault(); run(n); setText(''); setPick(0) }}>
                  <b>{n}</b><span>{hint}</span>
                </li>
              ))}
            </ul>
          ) : null}
          {logOpen ? <div className="vp-history" aria-label="Command history">{log.map((l, i) => <div key={i}>{l}</div>)}</div> : null}
          <div className="vp-line">
            <button type="button" className={`vp-logbtn ${logOpen ? 'on' : ''}`} title="Command history (F2)" aria-label="Command history" onClick={() => setLogOpen(!logOpen)}>☰</button>
            <form onSubmit={(ev) => { ev.preventDefault(); submit() }}>
              <label className={prompt.active ? 'asking' : ''}>{prompt.text}
                {prompt.options.map((o) => (
                  <button key={o.name} type="button" className="vp-opt" title={o.key === undefined ? `Change ${o.name}` : `Change ${o.name}: click, or type ${o.name[o.key].toUpperCase()} and press Enter`} onClick={() => { eng.current?.chooseOption(o.name); input.current?.focus() }}>
                    {o.key === undefined ? o.name : <>{o.name.slice(0, o.key)}<u>{o.name[o.key]}</u>{o.name.slice(o.key + 1)}</>}{o.value === '' ? null : <>=<b>{o.value}</b></>}
                  </button>
                ))}
                <span className="colon">:</span>
              </label>
              <input ref={input} className="vp-cmd" aria-label="Command line" value={text} spellCheck={false} autoComplete="off"
                onChange={(ev) => { setText(ev.target.value); setPick(0) }} onKeyDown={keyDown} />
            </form>
            <span className="vp-last">{log.at(-1)}</span>
          </div>
        </div>
        <div className="vp-status">
          <span className="dim">Metres</span>
          <span className="coords">{cursor ? `${cursor[0].toFixed(2)}, ${cursor[1].toFixed(2)}, ${cursor[2].toFixed(2)}` : ''}</span>
          <span className="spacer" />
          <button type="button" className={state.cplane === 'lot' ? 'on' : ''} title={`Active view's construction plane: ${state.plane}. Click to line every view up with the ${state.cplane === 'lot' ? 'world' : 'lot'}; type CPlane for more`}
            onClick={() => run(`CPlane ${state.cplane === 'lot' ? 'World' : 'Lot'}`)}>CPlane: {state.plane}</button>
          <button type="button" className={state.planar ? 'on' : ''} title="Planar: points without a snap stay on a plane through the last point" onClick={() => run('Planar')}>Planar</button>
          <span className="vp-gridmenu">
            <button type="button" className={state.grid ? 'on' : ''} title="Grid snap (F9)" onClick={() => run('Grid')}>Grid snap</button>
            <button type="button" className="size" title="Grid size" aria-label="Grid size" aria-expanded={gridMenu} onClick={() => setGridMenu(!gridMenu)}>{state.snapSize} m ▾</button>
            {gridMenu ? (
              <span className="vp-menu" role="menu">
                {GRID_SIZES.map((g) => <button key={g} type="button" role="menuitem" className={g === state.snapSize ? 'on' : ''} onClick={() => { eng.current?.setSnapSize(g); setGridMenu(false) }}>{g} m</button>)}
              </span>
            ) : null}
          </span>
          <button type="button" className={state.ortho ? 'on' : ''} title="Ortho (F8, or hold Shift)" onClick={() => run('Ortho')}>Ortho</button>
          <button type="button" className={state.osnap ? 'on' : ''} title="Object snap (F3)" onClick={() => run('Osnap')}>Osnap</button>
          {state.osnap ? SNAPS.map((n) => (
            <button key={n} type="button" className={`mini ${state.snaps.includes(n) ? 'on' : ''}`} onClick={() => eng.current?.toggleSnap(n)}>{n}</button>
          )) : null}
        </div>
      </div>
    </div>
  )
}
