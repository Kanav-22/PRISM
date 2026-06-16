/* Plot.tsx — the ONLY module that touches Plotly directly. Thin wrapper:
   Plotly.react on prop change, ResizeObserver for responsive sizing, purge on
   unmount. Theme-aware: layouts read CSS custom properties at draw time and the
   component re-renders when the store theme changes (same mechanism as the
   legacy charts.js `prism:theme` event).

   CODE-SPLIT (Phase D): this module — and therefore Plotly (~1.1 MB) — is loaded
   lazily through PlotLazy.tsx so the app shell paints instantly. The Plotly-free
   layout helpers live in plotTheme.ts; charts import THOSE synchronously and the
   Plot component lazily. Re-exported here too for any direct (eager) consumer. */
import { useEffect, useRef } from 'react'
import Plotly from 'plotly.js-basic-dist-min'
import { useLive } from '../store/live'
import { baseLayout } from './plotTheme'

export { cssVar, baseLayout, familyColor } from './plotTheme'

export interface PlotProps {
  data: unknown[]
  layout?: Record<string, unknown>
  height?: number
  ariaLabel?: string
}

export default function Plot({ data, layout, height = 300, ariaLabel }: PlotProps) {
  const ref = useRef<HTMLDivElement>(null)
  const theme = useLive((s) => s.theme)   // re-draw when the theme flips

  useEffect(() => {
    const el = ref.current
    if (!el) return
    void Plotly.react(el, data, { ...baseLayout(), height, ...layout },
                      { displayModeBar: false, responsive: true })
  }, [data, layout, height, theme])

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const ro = new ResizeObserver(() => { void Plotly.Plots.resize(el) })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  useEffect(() => {
    const el = ref.current
    return () => { if (el) Plotly.purge(el) }
  }, [])

  return <div ref={ref} role="img" aria-label={ariaLabel} style={{ minHeight: height }} />
}
