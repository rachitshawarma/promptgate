import { motion } from 'framer-motion'
import { alpha, colors } from '@/lib/theme'

/** Confidence axis 0 → 1 split into keep / LDP / redact by tau_low and tau_high. */
export function TauBands({ tauLow, tauHigh }: { tauLow: number; tauHigh: number }) {
  const bands = [
    { key: 'keep', label: 'Keep', sub: 'left unchanged', range: `< ${tauLow.toFixed(2)}`, from: 0, to: tauLow, color: '#8b919c' },
    { key: 'ldp', label: 'LDP', sub: 'character noise', range: `${tauLow.toFixed(2)} – ${tauHigh.toFixed(2)}`, from: tauLow, to: tauHigh, color: colors.ldp },
    { key: 'redact', label: 'Redact', sub: 'typed placeholder', range: `≥ ${tauHigh.toFixed(2)}`, from: tauHigh, to: 1, color: colors.brand },
  ]
  const spring = { type: 'spring', bounce: 0, duration: 0.35 } as const

  return (
    <div>
      <p className="mb-2 text-[11px] text-muted-foreground">Span confidence 0 → 1</p>
      <div className="flex h-3 gap-0.5 overflow-hidden rounded-full" role="img" aria-label={`Keep below ${tauLow}, LDP from ${tauLow} to ${tauHigh}, redact at or above ${tauHigh}`}>
        {bands.map((b) => (
          <motion.div
            key={b.key}
            animate={{ width: `${(b.to - b.from) * 100}%` }}
            transition={spring}
            style={{ background: alpha(b.color, 0.7) }}
          />
        ))}
      </div>
      <div className="mt-1 flex justify-between font-mono text-[10px] text-muted-foreground">
        <span>0</span>
        <span>1</span>
      </div>
      <ul className="mt-3 space-y-2">
        {bands.map((b) => (
          <li key={b.key} className="flex items-center gap-2.5 text-xs">
            <span className="size-2.5 shrink-0 rounded-sm" style={{ background: alpha(b.color, 0.7) }} />
            <span className="font-medium" style={{ color: b.color }}>{b.label}</span>
            <span className="text-muted-foreground">{b.sub}</span>
            <span className="ml-auto font-mono text-[11px] whitespace-nowrap tabular-nums">{b.range}</span>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-xs text-muted-foreground">
        Applies to spans whose action is Sanitize. API keys and passwords are always redacted, never perturbed.
      </p>
    </div>
  )
}
