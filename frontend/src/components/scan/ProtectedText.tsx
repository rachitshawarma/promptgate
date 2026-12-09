import { motion } from 'framer-motion'
import { useMemo } from 'react'
import { useReducedMotion } from '@/hooks/useReducedMotion'
import { placeholderSegments, protectedSegments } from '@/lib/segments'
import { alpha, colors, entityColor } from '@/lib/theme'
import type { Span } from '@/lib/types'
import { PlaceholderChip } from './PlaceholderChip'
import { SpanHoverCard } from './SpanHoverCard'

/** Text with `[TYPE_N]` placeholders as chips (used when no span alignment is possible). */
export function PlaceholderText({ text }: { text: string }) {
  return (
    <>
      {placeholderSegments(text).map((s, i) =>
        s.placeholder ? <PlaceholderChip key={i} text={s.text} /> : <span key={i}>{s.text}</span>,
      )}
    </>
  )
}

/** The text that leaves the machine: placeholders as chips, LDP noise marked per character. */
export function ProtectedText({
  original, protectedText, spans,
}: {
  original: string
  protectedText: string
  spans: Span[]
}) {
  const reduced = useReducedMotion()
  const segments = useMemo(
    () => protectedSegments(original, protectedText, spans),
    [original, protectedText, spans],
  )

  return (
    <p className="font-mono text-[13px] leading-7 break-words whitespace-pre-wrap">
      {segments === null ? (
        <PlaceholderText text={protectedText} />
      ) : (
        segments.map((seg, i) => {
          if (seg.kind === 'text') return <span key={i}>{seg.text}</span>
          if (seg.kind === 'placeholder') {
            return (
              <SpanHoverCard key={i} span={seg.span}>
                <motion.span
                  tabIndex={0}
                  className="outline-none focus-visible:ring-2 focus-visible:ring-brand"
                  initial={reduced ? false : { opacity: 0, scale: 0.92 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: reduced ? 0 : 0.2 + i * 0.03, duration: 0.2 }}
                >
                  <PlaceholderChip text={seg.text} />
                </motion.span>
              </SpanHoverCard>
            )
          }
          if (seg.kind === 'perturbed') {
            const color = entityColor(seg.span.type)
            return (
              <SpanHoverCard key={i} span={seg.span}>
                <span
                  tabIndex={0}
                  aria-label={`${seg.span.type} perturbed with local differential privacy`}
                  className="cursor-help outline-none focus-visible:ring-2 focus-visible:ring-brand"
                  style={{ borderBottom: `2px dashed ${color}` }}
                >
                  {seg.chars.map((ch, j) =>
                    ch.changed ? (
                      <span
                        key={j}
                        className="rounded-[2px]"
                        style={{ background: alpha(colors.ldp, 0.28), color: '#ddd3ff' }}
                      >
                        {ch.c}
                      </span>
                    ) : (
                      <span key={j}>{ch.c}</span>
                    ),
                  )}
                </span>
              </SpanHoverCard>
            )
          }
          return (
            <SpanHoverCard key={i} span={seg.span}>
              <span
                tabIndex={0}
                className="cursor-help outline-none focus-visible:ring-2 focus-visible:ring-brand"
                style={{ borderBottom: '2px dotted rgba(255,255,255,0.28)' }}
              >
                {seg.text}
              </span>
            </SpanHoverCard>
          )
        })
      )}
    </p>
  )
}
