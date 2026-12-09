import type { LucideIcon } from 'lucide-react'
import { Skeleton } from '@/components/ui/skeleton'

export function KpiCard({
  label, value, hint, icon: Icon, accent, loading,
}: {
  label: string
  value: string
  hint?: string
  icon: LucideIcon
  accent?: string
  loading?: boolean
}) {
  return (
    <div className="pg-card p-5">
      <div className="flex items-center justify-between text-muted-foreground">
        <span className="text-xs">{label}</span>
        <Icon className="size-4" style={accent ? { color: accent } : undefined} />
      </div>
      {loading ? (
        <Skeleton className="mt-3 h-8 w-24" />
      ) : (
        <p className="mt-2 text-3xl font-semibold tracking-tight tabular-nums">{value}</p>
      )}
      {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
    </div>
  )
}
