import { useMemo } from 'react'
import {
  Bar, BarChart, CartesianGrid, Cell, Legend as RLegend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { axisProps, chartTooltipProps } from '@/components/common/ChartTooltip'
import { Panel } from '@/components/common/Panel'
import { actionMeta, colors, entityColor, levelColor } from '@/lib/theme'
import { ACTIONS, type Stats } from '@/lib/types'

// Animations are off: the page refreshes every 15 s and re-animating charts would look jumpy.
const LEGEND_STYLE = { fontSize: 14, color: colors.muted, paddingTop: 8 }

function dayLabel(iso: string, isToday: boolean): string {
  if (isToday) return 'Today'
  const d = new Date(`${iso}T12:00:00Z`)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(undefined, { weekday: 'short' })
}

export function AuditCharts({ stats }: { stats: Stats }) {
  // Daily buckets for the last 7 days come from the backend, zero-filled, so the chart never jumps.
  const overTime = useMemo(
    () => stats.over_time.map((d, i, all) => ({
      label: dayLabel(d.time, i === all.length - 1),
      ALLOW: d.by_action.ALLOW ?? 0,
      SANITIZE: d.by_action.SANITIZE ?? 0,
      PRIVATE_ROUTE: d.by_action.PRIVATE_ROUTE ?? 0,
      BLOCK: d.by_action.BLOCK ?? 0,
    })),
    [stats],
  )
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
      <Panel title="Actions per day" description="Last 7 days, by policy decision" className="lg:col-span-3">
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={overTime} margin={{ top: 4, right: 8, left: -16, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke={colors.grid} />
              <XAxis dataKey="label" {...axisProps} interval={0} />
              <YAxis allowDecimals={false} {...axisProps} axisLine={false} />
              <Tooltip {...chartTooltipProps} />
              <RLegend iconType="circle" iconSize={10} wrapperStyle={LEGEND_STYLE} />
              {ACTIONS.map((a, i) => (
                <Bar
                  key={a}
                  dataKey={a}
                  name={actionMeta[a].label}
                  stackId="a"
                  fill={actionMeta[a].color}
                  fillOpacity={0.85}
                  radius={i === ACTIONS.length - 1 ? [3, 3, 0, 0] : 0}
                  maxBarSize={56}
                  isAnimationActive={false}
                />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Panel>

      <Panel title="Entity types detected" description="Total detections by type, coloured by group" className="lg:col-span-2">
        {/* Fixed height (fits all 14 types) so the panel never resizes when data arrives. */}
        <div className="h-80">
          {entities.length === 0 ? (
            <p className="grid h-full place-items-center text-base text-muted-foreground">No entities detected yet.</p>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={entities} layout="vertical" margin={{ top: 0, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid horizontal={false} stroke={colors.grid} />
                <XAxis type="number" allowDecimals={false} {...axisProps} />
                <YAxis
                  type="category"
                  dataKey="type"
                  width={108}
                  {...axisProps}
                  axisLine={false}
                  interval={0}
                  tick={{ fill: colors.muted, fontSize: 13, fontFamily: 'JetBrains Mono Variable, monospace' }}
                />
                <Tooltip {...chartTooltipProps} />
                <Bar dataKey="count" name="Detections" radius={[0, 3, 3, 0]} maxBarSize={20} isAnimationActive={false}>
                  {entities.map((e) => <Cell key={e.type} fill={entityColor(e.type)} fillOpacity={0.85} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </Panel>

      <Panel title="Risk levels" description="Share of requests per risk band">
        <div className="relative h-56">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Tooltip {...chartTooltipProps} />
              <Pie data={levels} dataKey="count" nameKey="level" innerRadius="62%" outerRadius="88%" paddingAngle={2} stroke="none" isAnimationActive={false}>
                {levels.map((l) => <Cell key={l.level} fill={levelColor[l.level]} />)}
              </Pie>
            </PieChart>
          </ResponsiveContainer>
          <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
            <div>
              <p className="text-3xl font-semibold tabular-nums">{stats.total}</p>
              <p className="text-sm text-muted-foreground">requests</p>
            </div>
          </div>
        </div>
        <ul className="mt-3 grid grid-cols-2 gap-2 text-sm">
          {['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'].map((l) => (
            <li key={l} className="flex items-center gap-2">
              <span className="size-2.5 rounded-full" style={{ background: levelColor[l] }} />
              <span className="text-muted-foreground">{l}</span>
              <span className="ml-auto tabular-nums">{stats.by_risk_level[l] ?? 0}</span>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  )
}
