/* api.ts — typed fetch wrappers for every backend endpoint the console uses.
   All errors normalize to ApiError with the backend's detail string when given. */
import type { BenchMeta, DiagnosisRow, ExplainReport, ReportEnvelope, WebReport } from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function jsonOrThrow<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let detail = `HTTP ${r.status}`
    try {
      const body = await r.json()
      if (body && typeof body.detail === 'string') detail = body.detail
    } catch { /* non-JSON error body */ }
    throw new ApiError(r.status, detail)
  }
  return r.json() as Promise<T>
}

export function getHealth(): Promise<{ status: string; classes: string[] }> {
  return fetch('/health').then((r) => jsonOrThrow(r))
}

export function getBench(): Promise<BenchMeta> {
  return fetch('/api/bench').then((r) => jsonOrThrow(r))
}

export function getDiagnoses(limit = 50): Promise<{ diagnoses: DiagnosisRow[] }> {
  return fetch(`/diagnoses?limit=${limit}`).then((r) => jsonOrThrow(r))
}

export function getDiagnosisReport(id: number): Promise<ReportEnvelope> {
  return fetch(`/diagnoses/${id}/report`).then((r) => jsonOrThrow(r))
}

export function postDiagnose(file: File, manualRpm?: number): Promise<WebReport> {
  const fd = new FormData()
  fd.append('file', file, file.name)
  const q = manualRpm !== undefined ? `?manual_rpm=${manualRpm}` : ''
  return fetch(`/api/diagnose${q}`, { method: 'POST', body: fd })
    .then((r) => jsonOrThrow(r))
}

export function postExplain(file: File, manualRpm?: number): Promise<ExplainReport> {
  const fd = new FormData()
  fd.append('file', file, file.name)
  const q = manualRpm !== undefined ? `?manual_rpm=${manualRpm}` : ''
  return fetch(`/api/explain${q}`, { method: 'POST', body: fd })
    .then((r) => jsonOrThrow(r))
}
