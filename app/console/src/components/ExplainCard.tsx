/* ExplainCard.tsx — Purely presentational: renders an ExplainReport from
   /api/explain as a structured audit card. No state, no side-effects.
   Physics is authoritative; model disagreements are surfaced, never hidden. */

import type { ExplainReport } from '../lib/types'
import { fmtNum, titleCase } from '../lib/format'

interface ExplainCardProps {
  explain: ExplainReport
}

/* Keys present in physics_energy that we always render in this order. */
const ENERGY_KEYS: Array<keyof Pick<NonNullable<ExplainReport['physics_energy']>, 'outer_race' | 'inner_race' | 'ball_fault'>> =
  ['outer_race', 'inner_race', 'ball_fault']

export default function ExplainCard({ explain }: ExplainCardProps) {
  /* ---- unavailable: only a note ---- */
  if (!explain.available) {
    return (
      <p className="muted" style={{ fontSize: 'var(--fs-sm)', marginTop: 'var(--s3)' }}>
        {explain.note ?? 'Model explainability not available for this recording.'}
      </p>
    )
  }

  const verdictAgree = explain.agree === true
  const verdictClass = `explain__verdict ${verdictAgree ? 'is-agree' : 'is-disagree'}`
  const verdictText = verdictAgree
    ? 'MODEL AGREES WITH PHYSICS'
    : 'DISAGREEMENT - physics wins (surfaced)'

  /* confidence % */
  const confPct = fmtNum((explain.confidence ?? 0) * 100, 1)

  return (
    <div>
      {/* ---- verdict banner ---- */}
      <div className={verdictClass}>{verdictText}</div>

      {/* ---- model vs physics row ---- */}
      <div className="explain__mv-row">
        <div className="explain__mv-item">
          <span className="explain__mv-label">Model</span>
          <span className="explain__mv-value">
            {titleCase(explain.predicted)} ({confPct}%)
          </span>
        </div>
        <div className="explain__mv-item">
          <span className="explain__mv-label">Physics sees</span>
          <span className="explain__mv-value">
            {titleCase(explain.physics_family ?? 'none')}
          </span>
        </div>
      </div>

      {/* ---- physics band energy ---- */}
      {explain.physics_energy !== undefined && (
        <>
          <div className="explain__section-head">Physics band energy</div>
          <div className="explain__band-table">
            {ENERGY_KEYS.map((key) => {
              const v = explain.physics_energy![key]
              if (v === undefined) return null
              return (
                <div className="explain__band-row" key={key}>
                  <span className="explain__band-label">{titleCase(key)}</span>
                  <span className="explain__band-value mono">{fmtNum(v, 6)}</span>
                </div>
              )
            })}
          </div>
        </>
      )}

      {/* ---- model-important frequencies ---- */}
      {explain.model_top_freqs !== undefined && explain.model_top_freqs.length > 0 && (
        <>
          <div className="explain__section-head">Model-important frequencies</div>
          <div className="explain__chips">
            {explain.model_top_freqs.map((pair, i) => (
              <span className="explain__chip" key={i}>
                {Math.round(pair[0])} Hz
              </span>
            ))}
          </div>
        </>
      )}

      {/* ---- overlay list ---- */}
      {explain.overlay !== undefined && explain.overlay.length > 0 && (
        <>
          <div className="explain__section-head">Fault-line overlay</div>
          <div className="explain__overlay-list">
            {explain.overlay.map((o, i) => (
              <div className="explain__overlay-item" key={i}>
                {o.label}: theory {fmtNum(o.theoretical_hz, 2)} Hz vs peak {fmtNum(o.peak_hz, 2)} Hz
              </div>
            ))}
          </div>
        </>
      )}

      {/* ---- counterfactual ---- */}
      {explain.counterfactual !== undefined && (() => {
        const cf = explain.counterfactual
        const freqList = cf.top_changed_freqs.map((p) => Math.round(p[0])).join(', ')
        const relChange = fmtNum(Math.round(cf.rel_change_pct * 10) / 10, 1)
        return (
          <>
            <div className="explain__section-head">Counterfactual</div>
            <div className="explain__cf-block">
              <div className="explain__cf-sentence">
                Minimal change to read healthy: {cf.success ? 'yes' : 'no'},
                ~{relChange}% at {freqList} Hz
              </div>
              <div className="explain__cf-note">
                Frame: this is what the model would need to change in the spectrum
                to call this reading healthy.
              </div>
            </div>
          </>
        )
      })()}

      {/* ---- footer notes ---- */}
      {(explain.note !== undefined || explain.arch !== undefined) && (
        <div className="explain__footer">
          {explain.note !== undefined && (
            <span className="explain__footer-note">{explain.note}</span>
          )}
          {explain.arch !== undefined && (
            <span className="explain__footer-arch mono">arch: {explain.arch}</span>
          )}
        </div>
      )}
    </div>
  )
}
