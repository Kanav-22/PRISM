/* types.ts — typed contracts for every backend shape the console consumes.
   Mirrors api/report.py (build_web_report), api/service.py (diagnosis rows),
   api/main.py (/api/bench, /diagnoses/{id}/report) and the unified /ws shape. */

export type Severity = 'healthy' | 'watch' | 'warning' | 'critical'

/* ------------------------------------------------------------ chart arrays */
export interface FaultLine {
  label: string
  hz: number
  family: string            // 'shaft' | 'BPFO' | 'BPFI' | 'FTF' | 'BSF' | 'BDF'
}

export interface SpectrumChart {
  freqs_hz: number[]
  amp: number[]
  fmax: number
}

export interface EnvelopeChart extends SpectrumChart {
  fault_lines: FaultLine[]
}

export interface OrbitChart {
  x: number[]
  y: number[]
  unit: string
}

/* ------------------------------------------------------------- web report */
export interface MatchedPeak {
  family: string
  label: string
  kind: string               // 'shaft' | 'harmonic' | 'sideband'
  order: number
  theoretical_hz: number
  peak_hz: number
  deviation_pct: number
  amp: number
}

export interface FaultFamily {
  orders: number[]
  max_amp: number
  n_sidebands: number
  lines: string[]
  confirmed: boolean
}

export interface OperatorSummary {
  state: string
  action: string
  badge: string              // 'NORMAL' | 'MONITORING' | 'WARNING' | 'CRITICAL'
  color: string              // 'ok' | 'watch' | 'warn' | 'crit'
}

export interface WebReport {
  file: string
  source_file?: string
  verdict: string
  severity: Severity
  health_index: number
  fs_source: number
  duration_s: number
  n_samples: number
  shaft: { fr_hz: number; rpm: number; source?: string; fr_est_hz?: number }
  geometry?: Record<string, unknown>
  iso: { v_rms_mm_s: number; zone: string; description?: string;
         band_hz?: number[]; method?: string } | null
  summary: string
  findings: string[]
  operator: OperatorSummary
  matched: MatchedPeak[]
  fault_families: Record<string, FaultFamily>
  charts: {
    spectrum: SpectrumChart
    envelope: EnvelopeChart
    orbit: OrbitChart | null
  }
  advice?: { text: string; citations: string[]; backend: string }
  recording_id?: number
  diagnosis_id?: number
}

/* -------------------------------------------------- storage summary rows */
export interface DiagnosisRow {
  id: number
  recording_id: number | null
  source: string
  verdict: string | null
  health_index: number | null
  severity: string | null
  shaft_rpm: number | null
  iso_zone: string | null
  model_class: string | null
  model_confidence: number | null
  matched_peaks: unknown
  notes: string
  created_at: string
}

/* GET /diagnoses/{id}/report */
export interface ReportEnvelope {
  available: boolean
  id?: number
  report?: WebReport
  summary?: DiagnosisRow     // present when available=false (pre-revamp row)
  detail?: string
}

/* ----------------------------------------------------------- /api/bench */
export interface BenchChannel {
  name: string
  unit: string
  index: number
  role: string               // 'model' | 'iso' | 'orbit' | 'ignore'
}

export interface BenchMeta {
  rig: string
  channels: BenchChannel[]
  routing: Record<string, string[]>
  bearing: { part_number: string | null; serial: string | null;
             estimated: boolean | null; Nb: number | null; Bd: number | null;
             Pd: number | null; theta_deg: number | null }
  iso_zones: Record<string, number>          // {A_B, B_C, C_D}
  health_thresholds: Record<string, number>  // {healthy_min, watch_min, warning_min}
  classes: { names: string[]; display: string[] }
}

/* --------------------------------------------------------- /api/explain
   Mirrors api/report.py build_explain() exactly:
   physics_energy = {outer_race, inner_race, ball_fault} band energies;
   model_top_freqs / top_changed_freqs are [hz, value] pairs. */
export interface ExplainOverlayLine {
  label: string
  theoretical_hz: number
  peak_hz: number
  amp: number
}

export interface ExplainReport {
  available: boolean
  predicted?: string
  confidence?: number
  probs?: Record<string, number>
  physics_family?: string | null
  agree?: boolean
  physics_energy?: Record<string, number>
  overlay?: ExplainOverlayLine[]
  model_top_freqs?: [number, number][]
  counterfactual?: { success: boolean; rel_change_pct: number;
                     top_changed_freqs: [number, number][] }
  arch?: string
  note?: string
}

/* -------------------------------------------------------------- /ws shape
   'latest' carries a summary ROW (or null on an empty DB);
   'diagnosis' carries the FULL web report (Phase A unified broadcast). */
export type WsMessage =
  | { event: 'latest'; report: DiagnosisRow | null }
  | { event: 'diagnosis'; report: WebReport }

/* A live feed entry normalized for display (built in lib/ws.ts). */
export interface FeedItem {
  at: string                 // ISO timestamp (client clock at receipt)
  verdict: string
  severity: string
  health_index: number | null
  file: string
  diagnosis_id?: number
}
