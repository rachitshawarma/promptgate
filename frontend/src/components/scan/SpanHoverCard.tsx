import { useState, type ReactNode } from 'react'
import { HoverCard, HoverCardContent, HoverCardTrigger } from '@/components/ui/hover-card'
import { entityColor, entityLabel, groupMeta, groupOf, levelColor, treatmentMeta } from '@/lib/theme'
import type { Span } from '@/lib/types'

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 py-1">
      <span className="text-muted-foreground">{label}</span>
      <span className="text-right font-medium">{children}</span>
    </div>
  )
}

/** Card describing one detected span. Opens on hover/focus, and on tap (phones have no hover). */
export function SpanHoverCard({ span, children }: { span: Span; children: ReactNode }) {
  const color = entityColor(span.type)
  const pct = Math.round(span.confidence * 100)
  const [open, setOpen] = useState(false)

  return (
    <HoverCard open={open} onOpenChange={setOpen} openDelay={80} closeDelay={60}>
      <HoverCardTrigger asChild onClick={() => setOpen((o) => !o)}>{children}</HoverCardTrigger>
      <HoverCardContent className="w-72 border border-line bg-popover p-0 text-sm">
        <div className="flex items-center gap-2 border-b border-line px-3 py-2.5">
          <span className="size-2 rounded-full" style={{ background: color }} />
          <span className="font-mono text-sm font-medium" style={{ color }}>{span.type}</span>
          <span className="ml-auto text-muted-foreground">{groupMeta[groupOf(span.type)].label}</span>
        </div>
        <div className="px-3 py-2">
          <Row label="Entity">{entityLabel[span.type] ?? span.type}</Row>
          <Row label="Confidence">
            <span className="inline-flex items-center gap-2">
              <span className="h-1.5 w-16 overflow-hidden rounded-full bg-white/10">
                <span className="block h-full rounded-full" style={{ width: `${pct}%`, background: color }} />
              </span>
              <span className="tabular-nums">{pct}%</span>
            </span>
          </Row>
          <Row label="Severity">
            <span style={{ color: levelColor[span.severity] }}>{span.severity}</span>
          </Row>
          <Row label="Source"><span className="font-mono">{span.source}</span></Row>
          <Row label="Treatment">{treatmentMeta[span.treatment].label}</Row>
        </div>
      </HoverCardContent>
    </HoverCard>
  )
}
