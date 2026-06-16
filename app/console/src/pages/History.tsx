/* History.tsx -- diagnosis log list, refetches on live feed growth. */
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getDiagnoses, ApiError } from '../lib/api'
import type { DiagnosisRow } from '../lib/types'
import SeverityBadge from '../components/SeverityBadge'
import Skeleton from '../components/Skeleton'
import { useLive } from '../store/live'
import './history.css'

export default function History() {
  const [rows, setRows] = useState<DiagnosisRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const navigate = useNavigate()
  const feedLen = useLive((s) => s.feed.length)

  useEffect(() => {
    let cancelled = false
    setError(null)
    getDiagnoses(50)
      .then(({ diagnoses }) => {
        if (!cancelled) setRows(diagnoses)
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : 'Failed to load history.')
        }
      })
    return () => { cancelled = true }
  }, [feedLen])

  // NOTE: App.tsx already wraps routes in <main class="page"> - no extra wrapper.
  return (
    <>
      <h1>History</h1>

      {rows === null && error === null && (
        <Skeleton height={280} />
      )}

      {error !== null && (
        <div className="history__error" role="alert">
          {error}
        </div>
      )}

      {rows !== null && error === null && rows.length === 0 && (
        <p className="placeholder">No diagnoses recorded yet.</p>
      )}

      {rows !== null && rows.length > 0 && (
        <section className="card">
          <p className="kicker">diagnosis log - {rows.length} shown</p>
          <div className="history__tablewrap">
            <table className="history__table">
              <thead>
                <tr>
                  <th className="num">#</th>
                  <th>Time</th>
                  <th>Source</th>
                  <th>Verdict</th>
                  <th className="num">Health</th>
                  <th className="num">RPM</th>
                  <th>ISO</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr
                    key={row.id}
                    tabIndex={0}
                    role="link"
                    onClick={() => navigate(`/history/${row.id}`)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') navigate(`/history/${row.id}`)
                    }}
                  >
                    <td className="num mono">{row.id}</td>
                    <td>{new Date(row.created_at).toLocaleString()}</td>
                    <td className="mono">{row.source}</td>
                    <td>
                      <span className="history__verdict">
                        <SeverityBadge severity={row.severity} />
                        <span className="history__verdict-text">{row.verdict}</span>
                      </span>
                    </td>
                    <td className="num mono">
                      {row.health_index === null ? '--' : Math.round(row.health_index)}
                    </td>
                    <td className="num mono">
                      {row.shaft_rpm === null ? '--' : Math.round(row.shaft_rpm)}
                    </td>
                    <td className="mono">{row.iso_zone ?? '--'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  )
}
