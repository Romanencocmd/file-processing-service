import { CheckCircle2, Clock3, Files, ShieldCheck } from 'lucide-react'

export default function OverviewStats({ files }) {
  const completed = files.filter((file) => file.status === 'completed').length
  const active = files.filter((file) => ['queued', 'processing'].includes(file.status)).length
  const clean = files.filter((file) => ['clean', 'skipped'].includes(file.virus_scan_status)).length
  const stats = [
    { label: 'Total files', value: files.length, icon: Files },
    { label: 'In pipeline', value: active, icon: Clock3 },
    { label: 'Completed', value: completed, icon: CheckCircle2 },
    { label: 'Cleared by scan', value: clean, icon: ShieldCheck },
  ]
  return (
    <section className="overview-stats" aria-label="Workspace summary">
      {stats.map(({ label, value, icon: Icon }) => (
        <div className="stat" key={label}>
          <Icon size={18} />
          <span><strong>{value}</strong><small>{label}</small></span>
        </div>
      ))}
    </section>
  )
}
