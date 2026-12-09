import { motion } from 'framer-motion'
import { useMemo } from 'react'
import { useReducedMotion } from '@/hooks/useReducedMotion'
import { originalSegments } from '@/lib/segments'
import { alpha, entityColor } from '@/lib/theme'
import type { Span, Treatment } from '@/lib/types'
import { SpanHoverCard } from './SpanHoverCard'

const UNDERLINE: Record<Treatment, string> = {
  redacted: 'solid',
  perturbed: 'dashed',
  kept: 'dotted',
}

/** The original prompt with each detected span highlighted in sequence. */
export function HighlightedText({ text, spans }: { text: string; spans: Span[] }) {
  const reduced = useReducedMotion()
  const segments = useMemo(() => originalSegments(text, spans), [text, spans])

  return (
    <p className="font-mono text-[13px] leading-7 break-words whitespace-pre-wrap">
      {segments.map((seg, i) => {
        if (!seg.span) return <span key={i}>{seg.text}</span>
        const color = entityColor(seg.span.type)
        const kept = seg.span.treatment === 'kept'
        return (
          <SpanHoverCard key={i} span={seg.span}>
            <motion.mark
              tabIndex={0}
              aria-label={`${seg.span.type}, ${Math.round(seg.span.confidence * 100)}% confidence, ${seg.span.treatment}`}
              className="cursor-help rounded-[3px] px-0.5 text-foreground outline-none focus-visible:ring-2 focus-visible:ring-brand"
              style={{
                borderBottom: `2px ${UNDERLINE[seg.span.treatment]} ${kept ? alpha(color, 0.6) : color}`,
              }}
              initial={reduced ? false : { backgroundColor: alpha(color, 0) }}
              animate={{ backgroundColor: alpha(color, kept ? 0.08 : 0.16) }}
              transition={{ delay: reduced ? 0 : 0.15 + (seg.order ?? 0) * 0.06, duration: 0.25 }}
            >
              {seg.text}
            </motion.mark>
          </SpanHoverCard>
        )
      })}
    </p>
  )
}
