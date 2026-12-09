import { useMemo } from 'react'
import {
  Bar, BarChart, CartesianGrid, Cell, Legend as RLegend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { axisProps, chartTooltipProps } from '@/components/common/ChartTooltip'
import { Panel } from '@/components/common/Panel'
import { actionMeta, colors, entityColor, levelColor } from '@/lib/theme'
import { ACTIONS, type AuditRow, type Stats } from '@/lib/types'

const MIN = 60_000
const HOUR = 60 * MIN
const DAY = 24 * HOUR

function bucketSize(rangeMs: number): number {
  if (rangeMs <= 2 * HOUR) return 5 * MIN
  if (rangeMs <= 2 * DAY) return HOUR
  return DAY
}

function formatBucket(ms: number, size: number): string {
  const d = new Date(ms)
  if (size >= DAY) return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
  return d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
}

/** Requests per time bucket, stacked by action. Bucket size adapts to the data's range. */
function useActionsOverTime(rows: AuditRow[]) {
  return useMemo(() => {
    const times = rows.map((r) => Date.parse(r.timestamp)).filter((t) => !Number.isNaN(t))
    if (!times.length) return []
    const min = Math.min(...times)
    const max = Math.max(...times)
    const size = bucketSize(max - min)
    const start = Math.floor(min / size) * size
    const count = Math.min(200, Math.floor((max - start) / size) + 1)
    const buckets = Array.from({ length: count }, (_, i) => ({
      t: start + i * size,
      label: formatBucket(start + i * size, size),
      ALLOW: 0, SANITIZE: 0, PRIVATE_ROUTE: 0, BLOCK: 0,
    }))
    rows.forEach((r, idx) => {
      const t = times[idx]
      const b = buckets[Math.min(count - 1, Math.floor((t - start) / size))]
      if (b && r.action in actionMeta) b[r.action as keyof typeof actionMeta] += 1
    })
    return buckets
  }, [rows])
}

export function AuditCharts({ stats, rows }: { stats: Stats; rows: AuditRow[] }) {
  const overTime = useActionsOverTime(rows)
  const entities = useMemo(
    () => Object.entries(stats.by_entity_type).map(([type, count]) => ({ type, count })).sort((a, b) => b.count - a.count),
    [stats],
  )
  const levels = useMemo(
    () => ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'].map((l) => ({ level: l, count: stats.by_risk_level[l] ?? 0 })).filter((l) => l.count > 0),
    [stats],
  )

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <Panel title="Actions over time" description="Requests per interval, by policy decision" className="lg:col-span-3">
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={overTime} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke={colors.grid} />
              <XAxis dataKey="label" {...axisProps} minTickGap={24} />
              <YAxis allowDecimals={false} {...axisProps} axisLine={false} />
              <Tooltip {...chartTooltipProps} />
              <RLegend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12, color: colors.muted, paddingTop: 8 }} />
              {ACTIONS.map((a, i) => (
                <Bar
                  key={a}
                  dataKey={a}
                  name={actionMeta[a].label}
                  stackId="a"
                  fill={actionMeta[a].color}
                  fillOpacity={0.85}
                  radius={i === ACTIONS.length - 1 ? [3, 3, 0, 0] : 0}
                  maxBarSize={28}
                />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Panel>

      <Panel title="Entity types detected" description="Total detections by type, coloured by group" className="lg:col-span-2">
        {entities.length === 0 ? (
          <p className="py-16 text-center text-sm text-muted-foreground">No entities detected yet.</p>
        ) : (
          <div style={{ height: Math.max(180, entities.length * 30) }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={entities} layout="vertical" margin={{ top: 0, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid horizontal={false} stroke={colors.grid} />
                <XAxis type="number" allowDecimals={false} {...axisProps} />
                <YAxis
                  type="category"
                  dataKey="type"
                  width={92}
                  {...axisProps}
                  axisLine={false}
                  tick={{ fill: colors.muted, fontSize: 11, fontFamily: 'JetBrains Mono Variable, monospace' }}
                />
                <Tooltip {...chartTooltipProps} />
                <Bar dataKey="count" name="Detections" radius={[0, 3, 3, 0]} maxBarSize={18}>
                  {entities.map((e) => <Cell key={e.type} fill={entityColor(e.type)} fillOpacity={0.85} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Panel>

      <Panel title="Risk levels" description="Share of requests per risk band">
        <div className="relative h-56">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Tooltip {...chartTooltipProps} />
              <Pie data={levels} dataKey="count" nameKey="level" innerRadius="62%" outerRadius="88%" paddingAngle={2} stroke="none">
                {levels.map((l) => <Cell key={l.level} fill={levelColor[l.level]} />)}
              </Pie>
            </PieChart>
          </ResponsiveContainer>
          <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
            <div>
              <p className="text-2xl font-semibold tabular-nums">{stats.total}</p>
              <p className="text-[11px] text-muted-foreground">requests</p>
            </div>
          </div>
        </div>
        <ul className="mt-3 grid grid-cols-2 gap-2 text-xs">
          {['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'].map((l) => (
            <li key={l} className="flex items-center gap-2">
              <span className="size-2 rounded-full" style={{ background: levelColor[l] }} />
              <span className="text-muted-foreground">{l}</span>
              <span className="ml-auto tabular-nums">{stats.by_risk_level[l] ?? 0}</span>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  )
}
