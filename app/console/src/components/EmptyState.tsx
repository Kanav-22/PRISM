/* EmptyState.tsx — muted placeholder paragraph for empty content areas.
   Uses the .placeholder class from app.css for styling. */
import type { ReactNode } from 'react'

interface EmptyStateProps {
  children: ReactNode
}

export default function EmptyState({ children }: EmptyStateProps) {
  return <p className="placeholder">{children}</p>
}
