/* HealthRing.tsx — SVG circular health gauge.
   - Track circle: stroke var(--line)
   - Value arc: stroke var(--sev, var(--accent)) so it inherits severity color
     when wrapped in a sev-* parent, falling back to accent otherwise.
   - Arc starts at 12 o'clock via rotate(-90deg) on the SVG.
   - Null value shows '--' instead of a number.
   - No animation (Phase D adds polish). */

interface HealthRingProps {
  value: number | null
  size?: number
}

export default function HealthRing({ value, size = 120 }: HealthRingProps) {
  const stroke = 8
  const radius = (size - stroke) / 2
  const circumference = 2 * Math.PI * radius
  const cx = size / 2
  const cy = size / 2

  const fraction = value !== null ? Math.min(1, Math.max(0, value / 100)) : 0
  const dashArray = circumference
  const dashOffset = circumference * (1 - fraction)

  const labelText = value !== null ? String(Math.round(value)) : '--'
  const valueFontSize = Math.round(size * 0.22)
  const subFontSize = Math.round(size * 0.13)

  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      style={{ transform: 'rotate(-90deg)', display: 'block' }}
      aria-label={`Health index: ${labelText}`}
      role="img"
    >
      {/* Track */}
      <circle
        cx={cx}
        cy={cy}
        r={radius}
        fill="none"
        stroke="var(--line)"
        strokeWidth={stroke}
      />
      {/* Value arc */}
      {value !== null && (
        <circle
          cx={cx}
          cy={cy}
          r={radius}
          fill="none"
          stroke="var(--sev, var(--accent))"
          strokeWidth={stroke}
          strokeDasharray={dashArray}
          strokeDashoffset={dashOffset}
          strokeLinecap="round"
        />
      )}
      {/* Center text — counter-rotate so it reads upright */}
      <text
        x={cx}
        y={cy}
        textAnchor="middle"
        dominantBaseline="middle"
        style={{ transform: `rotate(90deg)`, transformOrigin: `${cx}px ${cy}px` }}
      >
        <tspan
          fontSize={valueFontSize}
          fontWeight="600"
          fill="var(--ink)"
          fontFamily="var(--font)"
        >
          {labelText}
        </tspan>
        {value !== null && (
          <tspan
            fontSize={subFontSize}
            fill="var(--muted)"
            fontFamily="var(--font)"
            dx="1"
            dy={Math.round(valueFontSize * 0.1)}
          >
            /100
          </tspan>
        )}
      </text>
    </svg>
  )
}
