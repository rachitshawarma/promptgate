import { animate, motion, useMotionValue, useTransform } from 'framer-motion'
import { useEffect } from 'react'
import { useReducedMotion } from '@/hooks/useReducedMotion'
import { colors, levelColor } from '@/lib/theme'

// Bands follow CLAUDE.md: <0.50 LOW, <0.75 MEDIUM, <0.90 HIGH, else CRITICAL.
const BANDS = [
  { from: 0, to: 0.5, level: 'LOW' },
  { from: 0.5, to: 0.75, level: 'MEDIUM' },
  { from: 0.75, to: 0.9, level: 'HIGH' },
  { from: 0.9, to: 1, level: 'CRITICAL' },
] as const

const R = 80
const CX = 100
const CY = 96

function point(v: number, r = R): [number, number] {
  const a = Math.PI * (1 - v)
  return [CX + r * Math.cos(a), CY - r * Math.sin(a)]
}

function arc(from: number, to: number): string {
  const [x1, y1] = point(from)
  const [x2, y2] = point(to)
  return `M ${x1} ${y1} A ${R} ${R} 0 0 1 ${x2} ${y2}`
}

/** Semicircle gauge LOW → CRITICAL with a spring-animated needle (no overshoot). */
export function RiskMeter({ score, level }: { score: number; level: string }) {
  const reduced = useReducedMotion()
  const value = useMotionValue(0)
  const shown = useTransform(value, (v) => v.toFixed(2))
  const x2 = useTransform(value, (v) => point(v, R - 16)[0])
  const y2 = useTransform(value, (v) => point(v, R - 16)[1])
  const color = levelColor[level] ?? levelColor.LOW

  useEffect(() => {
    const target = Math.max(0, Math.min(1, score))
    if (reduced) {
      value.set(target)
      return
    }
    const controls = animate(value, target, { type: 'spring', bounce: 0, duration: 0.9 })
    return () => controls.stop()
  }, [score, reduced, value])

  return (
    <div className="flex flex-col items-center">
      <svg viewBox="0 0 200 112" className="w-full max-w-[260px]" role="img" aria-label={`Risk ${level}, score ${score.toFixed(2)}`}>
        <path d={arc(0, 1)} stroke={colors.track} strokeWidth="12" fill="none" strokeLinecap="round" />
        {BANDS.map((b) => (
          <path
            key={b.level}
            d={arc(b.from + 0.006, b.to - 0.006)}
            stroke={levelColor[b.level]}
            strokeOpacity={b.level === level ? 0.95 : 0.22}
            strokeWidth="12"
            fill="none"
          />
        ))}
        <motion.line x1={CX} y1={CY} x2={x2} y2={y2} stroke={colors.text} strokeWidth="2.5" strokeLinecap="round" />
        <circle cx={CX} cy={CY} r="6" fill={colors.bg} stroke={colors.text} strokeWidth="2" />
      </svg>
      <div className="-mt-1 text-center">
        <motion.p className="text-4xl font-semibold tracking-tight tabular-nums">{shown}</motion.p>
        <p className="mt-1 font-mono text-sm font-semibold tracking-[0.14em]" style={{ color }}>
          {level} RISK
        </p>
      </div>
    </div>
  )
}
