/* SeverityBadge.tsx — colored severity pill using sev-* token classes.
   The outer span sets the --sev / --sev-soft custom properties via the class;
   the inner .badge span is styled by app.css to use those tokens. */

interface SeverityBadgeProps {
  severity: string | null | undefined
}

export default function SeverityBadge({ severity }: SeverityBadgeProps) {
  const cls = severity || 'watch'
  const label = (severity || 'unknown').toUpperCase()
  return (
    <span className={`sev-${cls}`}>
      <span className="badge">{label}</span>
    </span>
  )
}
