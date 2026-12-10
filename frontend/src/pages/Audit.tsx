import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'
import { Activity, Ban, FlaskConical, Lock, RefreshCw, ShieldCheck, Timer, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { PageHeader } from '@/components/layout/PageHeader'
import { EmptyState } from '@/components/common/EmptyState'
import { KpiCard } from '@/components/common/KpiCard'
import { Panel } from '@/components/common/Panel'
import { AuditCharts } from '@/components/audit/AuditCharts'
import { AuditTable } from '@/components/audit/AuditTable'
import { useApi } from '@/hooks/useApi'
import { usePageTitle } from '@/hooks/usePageTitle'
import { api } from '@/lib/api'
import { actionMeta } from '@/lib/theme'

const TABLE_ROWS = 100
const AUTO_REFRESH_MS = 15_000
const loadRows = () => api.audit(TABLE_ROWS)

function pct(n: number, total: number): string {
  return total ? `${Math.round((n / total) * 100)}%` : '0%'
}

/** Two-step button: the first click arms it, the second (within 4 s) clears the demo rows. */
function ClearDemoButton({ count, onCleared }: { count: number; onCleared: () => void }) {
  const [armed, setArmed] = useState(false)
  const [busy, setBusy] = useState(false)
  const timer = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearTimeout(timer.current), [])

  const click = async () => {
    if (!armed) {
      setArmed(true)
      timer.current = window.setTimeout(() => setArmed(false), 4_000)
      return
    }
    window.clearTimeout(timer.current)
    setBusy(true)
    try {
      const { deleted } = await api.clearDemo()
      toast.success(`Removed ${deleted} demo rows`, { description: 'Real audit rows were kept.' })
      onCleared()
    } catch (e) {
      toast.error('Could not clear demo data', { description: e instanceof Error ? e.message : String(e) })
    } finally {
      setBusy(false)
      setArmed(false)
    }
  }

  return (
    <Button
      variant="outline"
      size="sm"
      onClick={() => void click()}
      disabled={busy}
      className={armed ? 'border-act-block/50 text-act-block hover:text-act-block' : 'border-line'}
    >
      <Trash2 />
      {armed ? 'Click again to confirm' : `Clear demo data (${count})`}
    </Button>
  )
}

export default function Audit() {
  usePageTitle('Audit')
  const stats = useApi(api.stats)
  const rows = useApi(loadRows)
  const s = stats.data
  const loading = stats.loading && !s
  const failed = !s && !stats.loading && stats.error != null
  const demoRows = s?.demo_rows ?? 0

  const { reload: reloadStats } = stats
  const { reload: reloadRows } = rows
  const reload = () => {
    reloadStats()
    reloadRows()
  }

  // Keep the page live during a demo: refresh quietly while the tab is visible.
  useEffect(() => {
    const id = window.setInterval(() => {
      if (document.visibilityState !== 'visible') return
      reloadStats()
      reloadRows()
    }, AUTO_REFRESH_MS)
    return () => window.clearInterval(id)
  }, [reloadStats, reloadRows])

  return (
    <>
      <PageHeader
        eyebrow="Audit"
        title="Audit log"
        description="What PromptGate decided, and how fast. Metadata only: no prompt text, detected values or replies are ever stored."
        actions={
          <>
            {demoRows > 0 && <ClearDemoButton count={demoRows} onCleared={reload} />}
            <Button variant="outline" size="sm" className="border-line" onClick={reload} disabled={stats.loading}>
              <RefreshCw className={stats.loading ? 'animate-spin' : undefined} /> Refresh
            </Button>
          </>
        }
      />

      {demoRows > 0 && (
        <p className="mb-4 inline-flex items-center gap-2 rounded-full border border-warn/30 bg-warn/10 px-3 py-1 text-sm text-warn">
          <FlaskConical className="size-4" />
          Includes {demoRows} seeded demo rows (scripts\seed_demo.py)
        </p>
      )}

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
          <Skeleton className="h-[380px] rounded-xl lg:col-span-3" />
          <Skeleton className="h-[420px] rounded-xl lg:col-span-2" />
          <Skeleton className="h-[420px] rounded-xl" />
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
            description="Every scan and chat message is recorded here as metadata. Scan a few prompts in the Playground, or run scripts\seed_demo.py for a week of sample data."
          >
            <Button asChild>
              <Link to="/playground">Open Playground</Link>
            </Button>
          </EmptyState>
        </Panel>
      ) : s ? (
        <div className="space-y-6">
          <AuditCharts stats={s} />
          <Panel
            title="Recent requests"
            description={
              <span className="inline-flex items-center gap-1.5">
                <Lock className="size-3.5" /> Metadata only. No prompt text is stored.
              </span>
            }
            actions={<span className="font-mono text-sm text-muted-foreground">latest {rows.data?.length ?? 0}</span>}
          >
            {rows.data ? (
              <AuditTable rows={rows.data} />
            ) : rows.error ? (
              <p className="text-base text-muted-foreground">Could not load the request list. Press Refresh.</p>
            ) : (
              <div className="space-y-2">
                {Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-12" />)}
              </div>
            )}
          </Panel>
        </div>
      ) : null}
    </>
  )
}
