import { useState } from 'react'
import {
  Bar, BarChart, CartesianGrid, Cell, Legend as RLegend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { ChevronDown } from 'lucide-react'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { axisProps, chartTooltipProps } from '@/components/common/ChartTooltip'
import { Panel } from '@/components/common/Panel'
import { isPromptGate, labelOf, numericKeys, type ResultSection } from '@/lib/results'
import { colors, groupMeta } from '@/lib/theme'
import { cn } from '@/lib/utils'

// Series palette: brand first, then the entity-group hues (all from the theme).
const SERIES = [colors.brand, groupMeta.name.color, groupMeta.id.color, colors.ldp, groupMeta.secret.color]

const fmt = (v: unknown) =>
  typeof v === 'number'
    ? Number.isInteger(v) && Math.abs(v) > 1 ? String(v) : Math.abs(v) <= 1 ? v.toFixed(3) : v.toFixed(2)
    : String(v ?? '—')

function MetricTable({ rows, exclude = [] }: { rows: Record<string, unknown>[]; exclude?: string[] }) {
  const keys = numericKeys(rows, exclude)
  return (
    <div className="-mx-5 overflow-x-auto">
      <Table>
        <TableHeader>
          <TableRow className="border-line hover:bg-transparent">
            <TableHead className="pl-5">System</TableHead>
            {keys.map((k) => <TableHead key={k} className="text-right last:pr-5">{k.replace(/_/g, ' ')}</TableHead>)}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r, i) => {
            const label = labelOf(r)
            const pg = isPromptGate(label)
            return (
              <TableRow key={i} className={cn('border-line', pg && 'bg-brand/[0.05]')}>
                <TableCell className={cn('pl-5 text-sm', pg && 'font-medium text-brand')}>{label}</TableCell>
                {keys.map((k) => (
                  <TableCell key={k} className="text-right font-mono text-xs tabular-nums last:pr-5">{fmt(r[k])}</TableCell>
                ))}
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
    </div>
  )
}

function GroupedBars({ rows, keys }: { rows: Record<string, unknown>[]; keys: string[] }) {
  const data = rows.map((r) => ({ ...r, __label: labelOf(r) }))
  return (
    <div className="h-96">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={colors.grid} />
          {/* Long system names: tilted and truncated so neighbouring labels never overlap. */}
          <XAxis
            dataKey="__label"
            {...axisProps}
            interval={0}
            angle={-24}
            textAnchor="end"
            height={96}
            tickFormatter={(v: string) => (v.length > 26 ? `${v.slice(0, 25)}…` : v)}
          />
          <YAxis {...axisProps} axisLine={false} domain={[0, 'auto']} />
          <Tooltip {...chartTooltipProps} />
          <RLegend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 14, color: colors.muted, paddingTop: 8 }} />
          {keys.map((k, i) => (
            <Bar key={k} dataKey={k} name={k.replace(/_/g, ' ')} fill={SERIES[i % SERIES.length]} radius={[3, 3, 0, 0]} maxBarSize={26}>
              {data.map((d, j) => (
                <Cell key={j} fillOpacity={isPromptGate(d.__label) ? 1 : 0.55} />
              ))}
            </Bar>
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

// Counts (n_prompts, n_*_spans) and the secondary measures stay in the table, not on the chart.
const isChartKey = (k: string) => !/(^n_|_n_|unchanged|token)/.test(k)
const metricOf = (k: string) => k.replace(/^(selective|whole)_/, '')

function SweepChart({ points }: { points: Record<string, unknown>[] }) {
  const all = numericKeys(points, ['epsilon'])
  const keys = all.filter(isChartKey).length ? all.filter(isChartKey) : all
  const metrics = [...new Set(keys.map(metricOf))]
  const colorOf = (k: string) => SERIES[metrics.indexOf(metricOf(k)) % SERIES.length]
  const data = [...points].sort((a, b) => Number(a.epsilon) - Number(b.epsilon))
  return (
    <div className="h-72">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 4, right: 12, left: -20, bottom: 0 }}>
          <CartesianGrid stroke={colors.grid} />
          <XAxis dataKey="epsilon" type="number" domain={['dataMin', 'dataMax']} {...axisProps} label={{ value: 'ε', position: 'insideBottomRight', fill: colors.muted, fontSize: 14, offset: -2 }} />
          <YAxis {...axisProps} axisLine={false} />
          <Tooltip {...chartTooltipProps} labelFormatter={(v) => `ε = ${String(v)}`} />
          <RLegend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 14, color: colors.muted, paddingTop: 8 }} />
          {keys.map((k) => (
            <Line key={k} dataKey={k} name={k.replace(/_/g, ' ')} stroke={colorOf(k)} strokeWidth={2}
              strokeDasharray={k.startsWith('whole') ? '5 4' : undefined}
              dot={{ r: 3, strokeWidth: 0, fill: colorOf(k) }} type="monotone" connectNulls />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

function RawView({ data }: { data: unknown }) {
  const [open, setOpen] = useState(false)
  return (
    <div>
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
        <ChevronDown className={cn('size-4 transition-transform', open && 'rotate-180')} />
        {open ? 'Hide' : 'Show'} raw JSON
      </button>
      {open && (
        <pre className="mt-3 max-h-96 overflow-auto rounded-lg border border-line bg-black/30 p-4 font-mono text-xs leading-5">
          {JSON.stringify(data, null, 2)}
        </pre>
      )}
    </div>
  )
}

const TITLES: Record<ResultSection['kind'], string> = {
  baselines: 'Baselines vs PromptGate',
  ablation: 'Ablations',
  per_type: 'Per entity type',
  language: 'English vs Hinglish F1',
  epsilon_sweep: 'Epsilon sweep',
  raw: 'Other results',
}

export function ResultSectionView({ section }: { section: ResultSection }) {
  const description = (
    <>
      <span className="font-mono">{section.file}</span>
      {section.note && <span> · {section.note}</span>}
    </>
  )
  const title = section.title ? `${TITLES[section.kind]} · ${section.title}` : TITLES[section.kind]

  return (
    <Panel title={title} description={description}>
      {section.kind === 'baselines' && (
        <div className="space-y-5">
          <GroupedBars rows={section.rows} keys={numericKeys(section.rows).filter((k) => ['precision', 'recall', 'f1'].includes(k)).length ? numericKeys(section.rows).filter((k) => ['precision', 'recall', 'f1'].includes(k)) : numericKeys(section.rows)} />
          <MetricTable rows={section.rows} />
        </div>
      )}
      {(section.kind === 'ablation' || section.kind === 'per_type') && (
        <div className="space-y-5">
          <GroupedBars rows={section.rows} keys={['precision', 'recall', 'f1'].filter((k) => numericKeys(section.rows).includes(k))} />
          <MetricTable rows={section.rows} />
        </div>
      )}
      {section.kind === 'language' && (
        <div className="space-y-5">
          <GroupedBars rows={section.rows} keys={numericKeys(section.rows).filter((k) => /f1/i.test(k))} />
          <MetricTable rows={section.rows} />
        </div>
      )}
      {section.kind === 'epsilon_sweep' && (
        <div className="space-y-5">
          <SweepChart points={section.points} />
          <MetricTable rows={section.points.map((p) => ({ system: `ε = ${String(p.epsilon)}`, ...p }))} exclude={['epsilon']} />
        </div>
      )}
      {section.kind === 'raw' && <RawView data={section.data} />}
    </Panel>
  )
}
