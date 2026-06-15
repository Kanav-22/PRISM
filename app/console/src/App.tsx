/* App.tsx — shell: HashRouter (works served from / or /console with no backend
   catch-all), top bar with nav + live-link LED + theme switch, page routes. */
import { useEffect, useState } from 'react'
import { HashRouter, NavLink, Route, Routes } from 'react-router-dom'
import { THEME_NAMES, useLive } from './store/live'
import Dashboard from './pages/Dashboard'
import Analyze from './pages/Analyze'
import History from './pages/History'
import HistoryDetail from './pages/HistoryDetail'

/** Seconds remaining until `at` (epoch ms), ticking once per second. Returns
    null when there is no pending retry. */
function useRetryCountdown(at: number | null): number | null {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (at == null) return
    setNow(Date.now())
    const id = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(id)
  }, [at])
  if (at == null) return null
  return Math.max(0, Math.ceil((at - now) / 1000))
}

function Led() {
  const connection = useLive((s) => s.connection)
  const nextRetryAt = useLive((s) => s.nextRetryAt)
  const retryIn = useRetryCountdown(connection === 'closed' ? nextRetryAt : null)
  const label = connection === 'open' ? 'live' :
                connection === 'connecting' ? 'linking' : 'link down'
  return (
    <span className={`led led--${connection}`} title={`WebSocket: ${connection}`}>
      <span className="led__dot" />
      {label}
      {connection === 'closed' && retryIn != null && (
        <span className="led__retry">
          {retryIn > 0 ? `retry ${retryIn}s` : 'retrying...'}
        </span>
      )}
    </span>
  )
}

function ThemeSwitch() {
  const theme = useLive((s) => s.theme)
  const setTheme = useLive((s) => s.setTheme)
  return (
    <span className="theme-switch" role="group" aria-label="Theme">
      {THEME_NAMES.map((t) => (
        <button key={t} className={t === theme ? 'active' : ''}
                aria-pressed={t === theme} onClick={() => setTheme(t)}>
          {t}
        </button>
      ))}
    </span>
  )
}

export default function App() {
  return (
    <HashRouter>
      <header className="topbar">
        <NavLink to="/" className="topbar__brand" aria-label="PRISM console home">
          <span className="topbar__mark" aria-hidden="true" />PRISM
        </NavLink>
        <nav className="topbar__nav" aria-label="Console sections">
          <NavLink to="/" end>Dashboard</NavLink>
          <NavLink to="/analyze">Analyze</NavLink>
          <NavLink to="/history">History</NavLink>
        </nav>
        <span className="topbar__right">
          <Led />
          <ThemeSwitch />
        </span>
      </header>
      <main className="page">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/analyze" element={<Analyze />} />
          <Route path="/history" element={<History />} />
          <Route path="/history/:id" element={<HistoryDetail />} />
        </Routes>
      </main>
    </HashRouter>
  )
}
