/* live.ts — zustand store for WS-driven live state + the app theme.
   The WebSocket client (lib/ws.ts) writes here from outside React; components
   subscribe with selectors. */
import { create } from 'zustand'
import type { DiagnosisRow, FeedItem, WebReport } from '../lib/types'

export type ConnectionState = 'connecting' | 'open' | 'closed'
export type ThemeName = 'night' | 'blueprint' | 'clinical'

const THEME_KEY = 'prism-theme'   // same key as the legacy SPA for continuity
const THEMES: ThemeName[] = ['night', 'blueprint', 'clinical']
const MAX_FEED = 50

function initialTheme(): ThemeName {
  try {
    const saved = localStorage.getItem(THEME_KEY)
    if (saved && (THEMES as string[]).includes(saved)) return saved as ThemeName
  } catch { /* storage unavailable */ }
  return 'night'
}

interface LiveState {
  connection: ConnectionState
  nextRetryAt: number | null          // epoch ms of the next reconnect attempt (closed only)
  latestRow: DiagnosisRow | null      // summary row from the 'latest' WS event
  latestReport: WebReport | null      // most recent FULL report ('diagnosis' event)
  feed: FeedItem[]                    // newest first
  theme: ThemeName

  setConnection: (c: ConnectionState) => void
  setNextRetry: (at: number | null) => void
  setLatestRow: (row: DiagnosisRow | null) => void
  pushDiagnosis: (report: WebReport) => void
  setTheme: (t: ThemeName) => void
}

export const useLive = create<LiveState>()((set) => ({
  connection: 'connecting',
  nextRetryAt: null,
  latestRow: null,
  latestReport: null,
  feed: [],
  theme: initialTheme(),

  setConnection: (connection) => set({ connection }),
  setNextRetry: (nextRetryAt) => set({ nextRetryAt }),
  setLatestRow: (latestRow) => set({ latestRow }),
  pushDiagnosis: (report) =>
    set((s) => {
      const item: FeedItem = {
        at: new Date().toISOString(),
        verdict: report.verdict,
        severity: report.severity,
        health_index: typeof report.health_index === 'number' ? report.health_index : null,
        file: report.file || report.source_file || '(unknown)',
        diagnosis_id: report.diagnosis_id,
      }
      return { latestReport: report, feed: [item, ...s.feed].slice(0, MAX_FEED) }
    }),
  setTheme: (theme) => {
    try { localStorage.setItem(THEME_KEY, theme) } catch { /* ignore */ }
    document.documentElement.dataset.theme = theme
    set({ theme })
  },
}))

export const THEME_NAMES = THEMES
