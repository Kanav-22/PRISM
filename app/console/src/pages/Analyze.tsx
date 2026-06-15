/* Analyze.tsx — Upload an OROS .txt recording, run /api/diagnose, render a
   full physics report, then optionally run /api/explain for model vs physics.
   State is cleared whenever a new file is selected (stale-report guard). */

import { useRef, useState, DragEvent, ChangeEvent } from 'react'
import type { WebReport, ExplainReport } from '../lib/types'
import { postDiagnose, postExplain, ApiError } from '../lib/api'
import Skeleton from '../components/Skeleton'
import ReportView from '../components/report/ReportView'
import ExplainCard from '../components/ExplainCard'
import './analyze.css'

/* Format bytes as kilobytes with one decimal place. */
function fmtKb(bytes: number): string {
  return (bytes / 1024).toFixed(1)
}

/* Parse RPM from the text-input value. Returns a valid positive finite number
   or undefined (meaning: use config default). */
function parseRpm(raw: string): number | undefined {
  const trimmed = raw.trim()
  if (trimmed === '') return undefined
  const n = Number(trimmed)
  if (!Number.isFinite(n) || n <= 0) return undefined
  return n
}

export default function Analyze() {
  /* ---- core state ---- */
  const [file, setFile] = useState<File | null>(null)
  const [rpm, setRpm] = useState<string>('')
  const [busy, setBusy] = useState<boolean>(false)
  const [report, setReport] = useState<WebReport | null>(null)
  const [error, setError] = useState<string | null>(null)

  /* ---- explain state ---- */
  const [explain, setExplain] = useState<ExplainReport | null>(null)
  const [explainBusy, setExplainBusy] = useState<boolean>(false)
  const [explainError, setExplainError] = useState<string | null>(null)

  /* ---- drop-zone hover ---- */
  const [isOver, setIsOver] = useState<boolean>(false)

  /* hidden <input> for click-to-browse */
  const inputRef = useRef<HTMLInputElement>(null)

  /* Accept a file — clears all downstream state (stale-report guard). */
  function acceptFile(f: File) {
    setFile(f)
    setReport(null)
    setError(null)
    setExplain(null)
    setExplainError(null)
  }

  /* ---- drag handlers ---- */
  function onDragOver(e: DragEvent<HTMLDivElement>) {
    e.preventDefault()
    setIsOver(true)
  }

  function onDragLeave() {
    setIsOver(false)
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault()
    setIsOver(false)
    const f = e.dataTransfer.files[0]
    if (f) acceptFile(f)
  }

  function onDropZoneClick() {
    inputRef.current?.click()
  }

  function onInputChange(e: ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0]
    if (f) acceptFile(f)
    /* reset so the same file can be selected again after clearing */
    e.target.value = ''
  }

  /* ---- submit diagnosis ---- */
  async function runDiagnosis() {
    if (!file || busy) return
    setBusy(true)
    setReport(null)
    setError(null)
    setExplain(null)
    setExplainError(null)

    try {
      const result = await postDiagnose(file, parseRpm(rpm))
      setReport(result)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  /* ---- submit explain ---- */
  async function runExplain() {
    if (!file || explainBusy) return
    setExplainBusy(true)
    setExplainError(null)

    try {
      const result = await postExplain(file, parseRpm(rpm))
      setExplain(result)
    } catch (e) {
      setExplainError(e instanceof ApiError ? e.message : String(e))
    } finally {
      setExplainBusy(false)
    }
  }

  return (
    <>
      <h1>Analyze</h1>

      {/* ---- upload card ---- */}
      <section className="card">
        <p className="kicker">run a diagnosis</p>

        {/* drop zone */}
        <div
          className={`analyze__drop${isOver ? ' is-over' : ''}`}
          onDragOver={onDragOver}
          onDragLeave={onDragLeave}
          onDrop={onDrop}
          onClick={onDropZoneClick}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') onDropZoneClick() }}
          aria-label="Drop zone: click or drag an OROS .txt file"
        >
          {file ? (
            <div className="analyze__drop-file">
              <span className="analyze__drop-name">{file.name}</span>
              <span className="analyze__drop-size mono">{fmtKb(file.size)} KB</span>
            </div>
          ) : (
            <span className="analyze__drop-hint">
              Drop an OROS .txt recording here or click to browse
            </span>
          )}
        </div>

        {/* hidden file input */}
        <input
          ref={inputRef}
          type="file"
          accept=".txt"
          style={{ display: 'none' }}
          onChange={onInputChange}
        />

        {/* RPM + run row */}
        <div className="analyze__rpm-row">
          <label htmlFor="analyze-rpm">
            Manual RPM (optional - overrides config)
          </label>
          <input
            id="analyze-rpm"
            className="analyze__rpm-input"
            type="number"
            step={1}
            min={0}
            value={rpm}
            onChange={(e) => setRpm(e.target.value)}
            placeholder="e.g. 1500"
          />
          <button
            className="analyze__run"
            disabled={!file || busy}
            onClick={runDiagnosis}
          >
            Run diagnosis
          </button>
        </div>
      </section>

      {/* ---- busy skeletons ---- */}
      {busy && (
        <div className="analyze__skeletons">
          <Skeleton height={120} />
          <Skeleton height={300} />
          <Skeleton height={300} />
        </div>
      )}

      {/* ---- error ---- */}
      {!busy && error !== null && (
        <div className="analyze__error">
          <div className="analyze__error-label">Diagnosis failed</div>
          <div className="analyze__error-text">{error}</div>
        </div>
      )}

      {/* ---- report ---- */}
      {!busy && report !== null && (
        <>
          <ReportView report={report} />

          {/* ---- explainability card ---- */}
          <section className="card">
            <p className="kicker">model explainability</p>

            {explain === null && !explainBusy && (
              <div className="analyze__explain-actions">
                <button
                  className="analyze__run"
                  disabled={explainBusy}
                  onClick={runExplain}
                >
                  Run model explainability
                </button>
                <p className="analyze__explain-note muted">
                  Compares the CWRU-pretrained model against independent physics.
                  Physics is authoritative.
                </p>
              </div>
            )}

            {explainBusy && <Skeleton height={180} />}

            {!explainBusy && explainError !== null && (
              <div className="analyze__error">
                <div className="analyze__error-label">Explainability failed</div>
                <div className="analyze__error-text">{explainError}</div>
              </div>
            )}

            {!explainBusy && explain !== null && (
              <ExplainCard explain={explain} />
            )}
          </section>
        </>
      )}
    </>
  )
}
