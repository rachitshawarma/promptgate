import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { ActionBadge } from '@/components/scan/ActionBadge'
import { entityColor, levelColor, routeLabel } from '@/lib/theme'
import type { AuditRow } from '@/lib/types'

function formatTime(ts: string): string {
  const d = new Date(ts)
  if (Number.isNaN(d.getTime())) return ts
  return d.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

function Counts({ counts, colored }: { counts: Record<string, number>; colored?: boolean }) {
  const entries = Object.entries(counts).filter(([, n]) => n > 0)
  if (!entries.length) return <span className="text-muted-foreground/60">—</span>
  return (
    <span className="flex flex-wrap gap-1">
      {entries.map(([k, n]) => (
        <span
          key={k}
          className="rounded border border-line px-1.5 py-px font-mono text-xs whitespace-nowrap"
          style={colored ? { color: entityColor(k) } : undefined}
        >
          {k}×{n}
        </span>
      ))}
    </span>
  )
}

export function AuditTable({ rows }: { rows: AuditRow[] }) {
  return (
    <div className="-mx-5 overflow-x-auto text-sm">
      <Table className="min-w-[1000px]">
        <TableHeader>
          <TableRow className="border-line hover:bg-transparent">
            <TableHead className="pl-5">Time</TableHead>
            <TableHead>Action</TableHead>
            <TableHead>Risk</TableHead>
            <TableHead>Entities</TableHead>
            <TableHead>Treatments</TableHead>
            <TableHead>Route</TableHead>
            <TableHead className="text-right">ε</TableHead>
            <TableHead className="text-right">Length</TableHead>
            <TableHead className="pr-5 text-right">Latency</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => (
            <TableRow key={r.id} className="border-line">
              <TableCell className="pl-5 whitespace-nowrap text-muted-foreground">
                {formatTime(r.timestamp)}
                <span className="mt-0.5 flex gap-1">
                  <span className="rounded border border-line px-1 font-mono text-xs">{r.source}</span>
                  {r.is_demo && <span className="rounded border border-warn/30 px-1 font-mono text-xs text-warn">demo</span>}
                </span>
              </TableCell>
              <TableCell><ActionBadge action={r.action} /></TableCell>
              <TableCell className="font-mono text-sm whitespace-nowrap">
                <span style={{ color: levelColor[r.risk_level] }}>{r.risk_level}</span>
                <span className="ml-1.5 text-muted-foreground">{r.risk_score.toFixed(2)}</span>
              </TableCell>
              <TableCell className="max-w-[240px]"><Counts counts={r.entity_counts} colored /></TableCell>
              <TableCell><Counts counts={r.treatment_counts} /></TableCell>
              <TableCell className="font-mono text-sm whitespace-nowrap">
                {r.source === 'scan' ? 'Scan only' : (routeLabel[r.route] ?? r.route)}
                {r.model && <span className="block text-xs text-muted-foreground">{r.model}</span>}
              </TableCell>
              <TableCell className="text-right font-mono text-sm tabular-nums">{r.epsilon_used ?? '—'}</TableCell>
              <TableCell className="text-right font-mono text-sm tabular-nums">{r.prompt_length}</TableCell>
              <TableCell className="pr-5 text-right font-mono text-sm tabular-nums">{r.latency_ms.toFixed(1)} ms</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
