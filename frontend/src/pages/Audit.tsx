import { Link } from 'react-router'
import { Activity, Ban, Lock, RefreshCw, ShieldCheck, Timer } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { PageHeader } from '@/components/layout/PageHeader'
import { EmptyState } from '@/components/common/EmptyState'
import { KpiCard } from '@/components/common/KpiCard'
import { Panel } from '@/components/common/Panel'
import { AuditCharts } from '@/components/audit/AuditCharts'
import { AuditTable } from '@/components/audit/AuditTable'
import { useApi } from '@/hooks/useApi'
import { api } from '@/lib/api'
import { actionMeta } from '@/lib/theme'

const loadRows = () => api.audit(1000)

function pct(n: number, total: number): string {
  return total ? `${Math.round((n / total) * 100)}%` : '0%'
}

export default function Audit() {
  const stats = useApi(api.stats)
  const rows = useApi(loadRows)
  const s = stats.data
  const loading = stats.loading && !s
  const failed = !s && !stats.loading && stats.error != null

  const reload = () => {
    stats.reload()
    rows.reload()
  }

  return (
    <>
      <PageHeader
        eyebrow="Audit"
        title="Audit log"
        description="What PromptGate decided, and how fast. Metadata only: no prompt text, detected values or replies are ever stored."
        actions={
          <Button variant="outline" size="sm" className="border-line" onClick={reload} disabled={stats.loading}>
            <RefreshCw className={stats.loading ? 'animate-spin' : undefined} /> Refresh
          </Button>
        }
      />

      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="Total requests" value={String(s?.total ?? 0)} icon={Activity} loading={loading} />
        <KpiCard
          label="Blocked"
          value={pct(s?.by_action.BLOCK ?? 0, s?.total ?? 0)}
          hint={`${s?.by_action.BLOCK ?? 0} requests`}
          icon={Ban}
          accent={actionMeta.BLOCK.color}
          loading={loading}
        />
        <KpiCard
          label="Sanitised"
          value={pct(s?.by_action.SANITIZE ?? 0, s?.total ?? 0)}
          hint={`${s?.by_action.SANITIZE ?? 0} requests`}
          icon={ShieldCheck}
          accent={actionMeta.SANITIZE.color}
          loading={loading}
        />
        <KpiCard
          label="Avg scan latency"
          value={`${(s?.avg_latency_ms ?? 0).toFixed(1)} ms`}
          icon={Timer}
          loading={loading}
        />
      </div>

      {loading ? (
        <div className="grid gap-6 lg:grid-cols-3">
          <Skeleton className="h-72 rounded-xl lg:col-span-3" />
          <Skeleton className="h-64 rounded-xl lg:col-span-2" />
          <Skeleton className="h-64 rounded-xl" />
        </div>
      ) : failed ? (
        <Panel>
          <EmptyState
            icon={Activity}
            title="Audit data unavailable"
            description="The API could not be reached. Start the backend and press Refresh."
          />
        </Panel>
      ) : s && s.total === 0 ? (
        <Panel>
          <EmptyState
            icon={Activity}
            title="No requests logged yet"
            description="Every chat message is recorded here as metadata. Send a few messages in Chat to fill this page."
          >
            <Button asChild>
              <Link to="/chat">Open Chat</Link>
            </Button>
          </EmptyState>
        </Panel>
      ) : s ? (
        <div className="space-y-6">
          <AuditCharts stats={s} rows={rows.data ?? []} />
          <Panel
            title="Recent requests"
            description={
              <span className="inline-flex items-center gap-1.5">
                <Lock className="size-3" /> Metadata only. No prompt text is stored.
              </span>
            }
            actions={<span className="font-mono text-[11px] text-muted-foreground">latest {Math.min(100, rows.data?.length ?? 0)}</span>}
          >
            {rows.data ? (
              <AuditTable rows={rows.data.slice(0, 100)} />
            ) : (
              <div className="space-y-2">
                {Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-9" />)}
              </div>
            )}
          </Panel>
        </div>
      ) : null}
    </>
  )
}
