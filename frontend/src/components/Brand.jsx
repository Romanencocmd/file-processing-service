import { Layers3 } from 'lucide-react'

export default function Brand({ compact = false }) {
  return (
    <div className={`brand${compact ? ' brand--compact' : ''}`} aria-label="FileFlow">
      <span className="brand__mark" aria-hidden="true">
        <Layers3 size={compact ? 17 : 20} strokeWidth={2.2} />
      </span>
      <span className="brand__name">FileFlow</span>
    </div>
  )
}
