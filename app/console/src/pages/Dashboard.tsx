/* Dashboard.tsx — live bench dashboard (Phase C). Headline panel is the
   BenchSchematic (SVG mimic of the physical rig, /api/bench-driven); beside it
   the current machine state, below it the health trend + clickable live feed.
   Live state comes from the /ws store; rows refetch when the feed grows. */
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useLive } from '../store/live'
import { getBench, getDiagnoses } from '../lib/api'
import type { BenchMeta, DiagnosisRow, WebReport } from '../lib/types'
import BenchSchematic from '../components/BenchSchematic'
import Trend from '../components/charts/Trend'
import HealthRing from '../components/HealthRing'
import Skeleton from '../components/Skeleton'
import './dashboard.css'

function sevClass(sev: string | null | undefined): string {
  return sev ? `sev-${sev}` : ''
}

/* Highest-amplitude CONFIRMED fault family, or null. Drives the schematic
   bearing highlight (both pedestals — single accelerometer, honesty note). */
function dominantFamily(report: WebReport | null): string | null {
  if (!report || !report.fault_families) return null
  let best: string | null = null
  let bestAmp = -Infinity
  for (const [fam, info] of Object.entries(report.fault_families)) {
    if (info.confirmed && info.max_amp > bestAmp) {
      best = fam
      bestAmp = info.max_amp
    }
  }
  return best
}

export default function Dashboard() {
  const connection = useLive((s) => s.connection)
  const latestRow = useLive((s) => s.latestRow)
  const latestReport = useLive((s) => s.latestReport)
  const feed = useLive((s) => s.feed)
  const feedLen = feed.length

  const [bench, setBench] = useState<BenchMeta | null>(null)
  const [rows, setRows] = useState<DiagnosisRow[] | null>(null)

  useEffect(() => {
    let on = true
    getBench().then((b) => { if (on) setBench(b) }).catch(() => { /* meta optional */ })
    return () => { on = false }
  }, [])

  useEffect(() => {
    let on = true
    getDiagnoses(40)
      .then((r) => { if (on) setRows(r.diagnoses) })
      .catch(() => { if (on) setRows([]) })
    return () => { on = false }
  }, [feedLen])

  const current = latestReport
    ? {
        severity: latestReport.severity as string,
        verdict: latestReport.verdict,
        health: latestReport.health_index,
        rpm: latestReport.shaft?.rpm ?? null,
        isoZone: latestReport.iso?.zone ?? null,
        isoV: latestReport.iso?.v_rms_mm_s ?? null,
        file: latestReport.file || latestReport.source_file || null,
        when: 'live',
      }
    : latestRow
      ? {
          severity: latestRow.severity ?? '',
          verdict: latestRow.verdict ?? '--',
          health: latestRow.health_index,
          rpm: latestRow.shaft_rpm,
          isoZone: latestRow.iso_zone,
          isoV: null,
          file: latestRow.source || null,
          when: new Date(latestRow.created_at).toLocaleString(),
        }
      : null

  const linkDown = connection === 'closed'
  const isoText = current?.isoZone
    ? `ISO ${current.isoZone}${current.isoV != null ? ` - ${current.isoV.toFixed(1)} mm/s` : ''}`
    : 'ISO n/a'

  return (
    <>
      <p className="kicker dash__kicker">live monitor - rotor test bench</p>
      <h1 className="dash__title">{bench?.rig ?? 'ZHT1'}</h1>

      <div className="dash">
        <section className={`card dash__bench ${sevClass(current?.severity)}`}
                 aria-label="Bench schematic">
          <p className="kicker">bench schematic</p>
          <BenchSchematic
            bench={bench}
            severity={current?.severity ?? null}
            rpm={current?.rpm ?? null}
            isoZone={current?.isoZone ?? null}
            faultFamily={dominantFamily(latestReport)}
            linkDown={linkDown}
          />
        </section>

        <section className={`card dash__status ${sevClass(current?.severity)}`}
                 aria-label="Current state">
          <p className="kicker">current state</p>
          {current ? (
            <div className="dash__state">
              <span className="badge">{(current.severity || 'unknown').toUpperCase()}</span>
              <h2 className="mono dash__verdict">{current.verdict}</h2>
              <div className="dash__ring">
                <HealthRing value={current.health} size={116} />
                <span className="dash__ringlabel">health index</span>
              </div>
              <p className="mono dash__meta">
                {isoText}
                {current.rpm != null && current.rpm > 0
                  ? ` - ${Math.round(current.rpm)} rpm` : ''}
              </p>
              <p className="muted mono dash__meta">
                {current.file ? `${current.file} - ` : ''}{current.when}
              </p>
            </div>
          ) : (
            <p className="placeholder">
              {connection === 'open'
                ? 'Connected - no diagnoses yet. Drop a recording in the watched folder or run one in Analyze.'
                : connection === 'connecting'
                  ? 'Connecting to the live channel...'
                  : 'Live link down - reconnecting with backoff.'}
            </p>
          )}
        </section>

        <section className="card dash__trend" aria-label="Health trend">
          <p className="kicker">health trend</p>
          {rows === null ? (
            <Skeleton height={260} />
          ) : rows.length > 0 ? (
            <Trend rows={rows} />
          ) : (
            <p className="muted dash__empty">No diagnoses recorded yet.</p>
          )}
        </section>

        <section className="card dash__feed" aria-label="Live feed">
          <p className="kicker">live feed</p>
          {feed.length === 0 ? (
            <p className="muted dash__empty">
              Events appear here as the watcher processes recordings.
            </p>
          ) : (
            <ul className="dash__feedlist">
              {feed.map((f, i) => {
                const body = (
                  <>
                    <span className="badge">{f.severity}</span>
                    <span className="dash__feedverdict">{f.verdict}</span>
                    <span className="muted">
                      {' '}health {f.health_index ?? '--'} - {f.file} -{' '}
                      {new Date(f.at).toLocaleTimeString()}
                    </span>
                  </>
                )
                return (
                  <li key={`${f.at}-${i}`} className={`mono ${sevClass(f.severity)}`}>
                    {f.diagnosis_id != null ? (
                      <Link className="dash__feedlink" to={`/history/${f.diagnosis_id}`}>
                        {body}
                      </Link>
                    ) : (
                      <span className="dash__feedlink">{body}</span>
                    )}
                  </li>
                )
              })}
            </ul>
          )}
        </section>
      </div>
    </>
  )
}
