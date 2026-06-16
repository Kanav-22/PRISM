/* HistoryDetail.tsx -- drill-down: full persisted report or summary-only fallback. */
import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { getDiagnosisReport, ApiError } from '../lib/api'
import type { ReportEnvelope } from '../lib/types'
import SeverityBadge from '../components/SeverityBadge'
import Skeleton from '../components/Skeleton'
import ReportView from '../components/report/ReportView'
import { fmtNum } from '../lib/format'
import './history.css'

export default function HistoryDetail() {
  const { id } = useParams()
  const numId = Number(id)

  const [env, setEnv] = useState<ReportEnvelope | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!id) return
    let cancelled = false
    setEnv(null)
    setError(null)
    getDiagnosisReport(numId)
      .then((data) => {
        if (!cancelled) setEnv(data)
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : 'Failed to load report.')
        }
      })
    return () => { cancelled = true }
  }, [id, numId])

  // NOTE: App.tsx already wraps routes in <main class="page"> - no extra wrapper.
  return (
    <>
      <Link to="/history" className="history__back">&lt;- History</Link>
      <h1>Diagnosis #{id}</h1>

      {env === null && error === null && (
        <Skeleton height={320} />
      )}

      {error !== null && (
        <div className="history__error" role="alert">
          {error}
        </div>
      )}

      {env !== null && env.available === false && (
        <section className="card">
          <p className="kicker">summary only - recorded before report persistence</p>
          {env.detail && <p className="muted" style={{ marginBottom: 'var(--s4)' }}>{env.detail}</p>}
          {env.summary !== undefined && (
            <dl className="history__defgrid">
              <dt className="history__deflabel">Verdict</dt>
              <dd className="history__defvalue">
                <span style={{ display: 'flex', alignItems: 'center', gap: '.5rem', flexWrap: 'wrap' }}>
                  <SeverityBadge severity={env.summary.severity} />
                  <span>{env.summary.verdict}</span>
                </span>
              </dd>

              <dt className="history__deflabel">Health</dt>
              <dd className="history__defvalue">
                {env.summary.health_index === null
                  ? '--'
                  : fmtNum(Math.round(env.summary.health_index), 0)}
              </dd>

              <dt className="history__deflabel">RPM</dt>
              <dd className="history__defvalue">
                {env.summary.shaft_rpm === null
                  ? '--'
                  : fmtNum(Math.round(env.summary.shaft_rpm), 0)}
              </dd>

              <dt className="history__deflabel">ISO Zone</dt>
              <dd className="history__defvalue">{env.summary.iso_zone ?? '--'}</dd>

              <dt className="history__deflabel">Source</dt>
              <dd className="history__defvalue mono">{env.summary.source}</dd>

              <dt className="history__deflabel">Created</dt>
              <dd className="history__defvalue">
                {new Date(env.summary.created_at).toLocaleString()}
              </dd>

              {env.summary.notes && (
                <>
                  <dt className="history__deflabel">Notes</dt>
                  <dd className="history__defvalue history__defvalue--muted">{env.summary.notes}</dd>
                </>
              )}
            </dl>
          )}
        </section>
      )}

      {env !== null && env.available === true && env.report !== undefined && (
        <ReportView report={env.report} />
      )}
    </>
  )
}
