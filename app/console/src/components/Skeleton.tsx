/* Skeleton.tsx — pulsing placeholder div for loading states.
   Uses a <style> tag to define the keyframe inline so no separate CSS file is needed.
   Background and border-radius use design tokens via inline styles. */

interface SkeletonProps {
  height?: number
}

export default function Skeleton({ height = 40 }: SkeletonProps) {
  return (
    <>
      <style>{`
        @keyframes prism-skeleton-pulse {
          0%, 100% { opacity: 1; }
          50%       { opacity: 0.4; }
        }
        .prism-skeleton {
          animation: prism-skeleton-pulse 1.4s ease-in-out infinite;
        }
        @media (prefers-reduced-motion: reduce) {
          .prism-skeleton { animation: none; opacity: 0.7; }
        }
      `}</style>
      <div
        className="prism-skeleton"
        style={{
          height,
          background: 'var(--surface-2)',
          borderRadius: 'var(--r-sm)',
        }}
        aria-hidden="true"
      />
    </>
  )
}
