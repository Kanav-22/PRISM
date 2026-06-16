/* PlotLazy.tsx — lazy Suspense boundary around the Plotly-backed Plot (Phase D
   code-split). Charts import THIS instead of ./Plot, so Plotly (~1.1 MB) is
   pulled in a separate async chunk only when a chart first renders; the app
   shell paints immediately. The Suspense fallback is the existing Skeleton at
   the chart's own height, so each chart card shows a pulsing placeholder while
   the Plotly chunk streams in.

   `import type` is erased at build time — it does NOT pull Plot.tsx (or Plotly)
   into this eager module. Only the dynamic import() does, and that is async. */
import { Suspense, lazy } from 'react'
import Skeleton from './Skeleton'
import type { PlotProps } from './Plot'

const LazyPlot = lazy(() => import('./Plot'))

export default function Plot(props: PlotProps) {
  return (
    <Suspense fallback={<Skeleton height={props.height ?? 300} />}>
      <LazyPlot {...props} />
    </Suspense>
  )
}
