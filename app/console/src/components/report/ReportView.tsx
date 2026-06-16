/* ReportView.tsx -- shared full-diagnosis report renderer.
   Used by the Analyze page (after upload) and the History drill-down view.
   Wrapper div carries sev-* class so all severity tokens cascade to children.
   ASCII-only; TypeScript strict (no any, no unused vars/params). */

import './report.css'
import type { WebReport, MatchedPeak, FaultFamily } from '../../lib/types'
import { fmtNum, fmtSigned, isoLabel } from '../../lib/format'
import HealthRing from '../HealthRing'
import Spectrum from '../charts/Spectrum'
import Envelope from '../charts/Envelope'
import Orbit from '../charts/Orbit'

/* -------------------------------------------------------------------------- */
/*  Helpers                                                                    */
/* -------------------------------------------------------------------------- */

/** Format an amplitude value using toPrecision(3); guard non-finite -> '--'. */
function fmtAmp(v: unknown): string {
  const n = Number(v)
  if (!isFinite(n)) return '--'
  return n.toPrecision(3)
}

/* -------------------------------------------------------------------------- */
/*  Sub-components                                                             */
/* -------------------------------------------------------------------------- */

function MatchedTable({ rows }: { rows: MatchedPeak[] }) {
  if (!rows.length) {
    return (
      <p className="muted report__empty">
        No fault-frequency matches above threshold.
      </p>
    )
  }

  return (
    <div className="report__tablewrap">
      <table className="report__table">
        <thead>
          <tr>
            <th>Line</th>
            <th>Family</th>
            <th className="report__num">Theory (Hz)</th>
            <th className="report__num">Peak (Hz)</th>
            <th className="report__num">Dev</th>
            <th className="report__num">Amp</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((m, i) => (
            <tr key={i}>
              <td>{m.label}</td>
              <td>
                <span className={`report__fam mono fam-${m.family}`}>
                  {m.family}
                </span>
              </td>
              <td className="report__num mono">{fmtNum(m.theoretical_hz, 2)}</td>
              <td className="report__num mono">{fmtNum(m.peak_hz, 2)}</td>
              <td className="report__num mono">{fmtSigned(m.deviation_pct, 2, '%')}</td>
              <td className="report__num mono">{fmtAmp(m.amp)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function FaultFamilyChips({
  families,
}: {
  families: Record<string, FaultFamily>
}) {
  const entries = Object.entries(families)
  if (!entries.length) {
    return <p className="muted report__empty">No fault family data.</p>
  }

  return (
    <div className="report__families">
      {entries.map(([name, info]) => (
        <div
          key={name}
          className={`report__family${info.confirmed ? ' is-confirmed' : ''}`}
        >
          <span className="report__fam mono">{name}</span>
          <span className="report__family-status">
            {info.confirmed ? 'confirmed' : 'not confirmed'}
          </span>
          <span className="report__family-detail muted">
            {info.orders.length} harmonics - {info.n_sidebands} sidebands
          </span>
        </div>
      ))}
    </div>
  )
}

/* -------------------------------------------------------------------------- */
/*  Main export                                                                */
/* -------------------------------------------------------------------------- */

export default function ReportView({ report }: { report: WebReport }) {
  return (
    <div className={`report sev-${report.severity}`}>

      {/* ------------------------------------------------------------------ */}
      {/* a) HEADER card                                                      */}
      {/* ------------------------------------------------------------------ */}
      <div className="card report__head">
        <p className="kicker">diagnosis - {report.file}</p>

        <div className="report__head-body">
          {/* LEFT column: operator summary */}
          <div className="report__head-left">
            <span className="badge">{report.operator.badge}</span>
            <h2>{report.operator.state}</h2>
            <p>{report.operator.action}</p>
            <p className="muted">{report.summary}</p>
          </div>

          {/* RIGHT column: health ring + meta */}
          <div className="report__head-right">
            <div className="report__ring-wrap">
              <HealthRing value={report.health_index} size={132} />
              <span className="mono report__ring-label">health index</span>
            </div>

            <span className="mono report__iso">
              {isoLabel(report.iso?.zone, report.iso?.v_rms_mm_s)}
            </span>

            <p className="mono report__meta">
              {Math.round(report.shaft.rpm)} rpm - 1X {fmtNum(report.shaft.fr_hz, 2)} Hz
            </p>
            <p className="mono muted report__meta">
              {fmtNum(report.fs_source, 0)} Hz src - {fmtNum(report.duration_s, 1)} s -{' '}
              {report.n_samples} samples
            </p>
          </div>
        </div>
      </div>

      {/* ------------------------------------------------------------------ */}
      {/* b) CHARTS grid                                                      */}
      {/* ------------------------------------------------------------------ */}
      <div className="report__charts">
        {/* 1. Velocity spectrum */}
        <div className="card">
          <p className="kicker">velocity spectrum - 0-2 kHz</p>
          <Spectrum chart={report.charts.spectrum} />
        </div>

        {/* 2. Envelope spectrum */}
        <div className="card">
          <p className="kicker">envelope spectrum - fault lines</p>
          <Envelope chart={report.charts.envelope} />
        </div>

        {/* 3. Shaft orbit */}
        <div className="card">
          <p className="kicker">shaft orbit - proximity probes</p>
          <Orbit chart={report.charts.orbit} />
        </div>

        {/* 4. Matched fault frequencies */}
        <div className="card">
          <p className="kicker">matched fault frequencies</p>
          <MatchedTable rows={report.matched} />
        </div>
      </div>

      {/* ------------------------------------------------------------------ */}
      {/* d) FINDINGS card                                                    */}
      {/* ------------------------------------------------------------------ */}
      <div className="card">
        <p className="kicker">findings</p>
        {report.findings.length ? (
          <ul className="report__findings">
            {report.findings.map((f, i) => (
              <li key={i}>{f}</li>
            ))}
          </ul>
        ) : (
          <p className="muted report__empty">No findings.</p>
        )}
      </div>

      {/* ------------------------------------------------------------------ */}
      {/* e) FAULT FAMILIES card                                              */}
      {/* ------------------------------------------------------------------ */}
      <div className="card">
        <p className="kicker">fault families</p>
        <FaultFamilyChips families={report.fault_families} />
      </div>

      {/* ------------------------------------------------------------------ */}
      {/* f) ADVICE card (conditional)                                        */}
      {/* ------------------------------------------------------------------ */}
      {report.advice && (
        <div className="card">
          <p className="kicker">advisor</p>
          <div className="report__advice-text">
            {report.advice.text
              .split('\n')
              .filter((line) => line.trim() !== '')
              .map((line, i) => (
                <p key={i}>{line}</p>
              ))}
          </div>
          <p className="mono muted report__meta">via {report.advice.backend}</p>
          {report.advice.citations.length > 0 && (
            <div className="report__citations">
              {report.advice.citations.map((c, i) => (
                <span key={i} className="report__citation mono">
                  {c}
                </span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
