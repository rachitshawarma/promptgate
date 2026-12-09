import { colors } from '@/lib/theme'

/** Shared Recharts tooltip styling so every chart matches the theme. */
export const chartTooltipProps = {
  cursor: { fill: 'rgba(255,255,255,0.03)', stroke: colors.line },
  contentStyle: {
    background: '#14171b',
    border: `1px solid ${colors.line}`,
    borderRadius: 8,
    fontSize: 12,
    color: colors.text,
    boxShadow: '0 10px 30px rgba(0,0,0,0.4)',
  },
  labelStyle: { color: colors.muted, marginBottom: 4 },
  itemStyle: { color: colors.text, padding: 0 },
} as const

export const axisProps = {
  stroke: colors.muted,
  tick: { fill: colors.muted, fontSize: 11 },
  tickLine: false,
  axisLine: { stroke: colors.line },
} as const
