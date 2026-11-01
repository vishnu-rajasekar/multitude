// Multitude app shell: one page per use case, in order. The study state is shared by all pages.
import { rhinoHost } from './bridge'
import { BriefPage } from './pages/BriefPage'
import { DecidePage } from './pages/DecidePage'
import { DesignPage } from './pages/DesignPage'
import { EvaluatePage } from './pages/EvaluatePage'
import { RulesPage } from './pages/RulesPage'
import { SitePage } from './pages/SitePage'
import { PAGES, useStudy } from './study'
import { useStored, LogoMark } from './ui'
import type { Theme } from './viewport/engine'

export default function App() {
  const s = useStudy()
  const [theme, setTheme] = useStored<Theme>('theme', 'dark')
  // Set while rendering, not in an effect: the maps read it as they mount.
  document.documentElement.dataset.theme = theme
  const needsStudy = (id: string) => id !== 'site' && !s.pid
  return (
    <div className={`shell ${rhinoHost ? 'in-rhino' : ''}`}>
      <header className="top">
        <b className="brand"><LogoMark size={13} />Multitude</b>
        <nav>
          {PAGES.map((p) => (
            <button key={p.id} type="button" className={s.page === p.id ? 'on' : ''} disabled={needsStudy(p.id)}
              title={p.use} onClick={() => s.go(p.id)}>
              {p.label}
            </button>
          ))}
        </nav>
        <span className="spacer" />
        {s.busy ? <span className="busy">{s.busy}…</span> : null}
        {s.site && s.pid ? <span className="dim">{s.site.site.address} · {s.pid}</span> : null}
        <a className="dim" href="/workflow.html" target="_blank" rel="noreferrer">workflow</a>
        <button type="button" className="theme" title="Light or dark" aria-label="Switch between light and dark" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>{theme === 'dark' ? '○' : '●'}</button>
      </header>
      {s.error ? <div className="error" onClick={() => s.setError(null)}>{s.error}</div> : null}
      {s.page === 'site' ? <SitePage s={s} /> : null}
      {s.page === 'rules' ? <RulesPage key={theme} s={s} /> : null}
      {s.page === 'brief' ? <BriefPage s={s} /> : null}
      {s.page === 'design' ? <DesignPage s={s} theme={theme} /> : null}
      {s.page === 'evaluate' ? <EvaluatePage key={theme} s={s} /> : null}
      {s.page === 'decide' ? <DecidePage s={s} /> : null}
    </div>
  )
}
