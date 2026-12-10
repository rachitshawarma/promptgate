import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { cleanSpans } from '@/lib/segments'
import { entityColor, levelColor, treatmentMeta } from '@/lib/theme'
import type { Span } from '@/lib/types'

export function DetectionsTable({ spans }: { spans: Span[] }) {
  const rows = cleanSpans(spans)
  return (
    <div className="-mx-5 overflow-x-auto text-sm">
      <Table className="min-w-[600px]">
        <TableHeader>
          <TableRow className="border-line hover:bg-transparent">
            <TableHead className="sticky left-0 bg-surface pl-5">Type</TableHead>
            <TableHead>Value</TableHead>
            <TableHead className="text-right">Confidence</TableHead>
            <TableHead>Severity</TableHead>
            <TableHead>Source</TableHead>
            <TableHead className="pr-5">Treatment</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((s) => (
            <TableRow key={`${s.start}-${s.end}`} className="border-line">
              <TableCell className="sticky left-0 bg-surface pl-5">
                <span className="inline-flex items-center gap-2 font-mono text-sm" style={{ color: entityColor(s.type) }}>
                  <span className="size-1.5 rounded-full" style={{ background: entityColor(s.type) }} />
                  {s.type}
                </span>
              </TableCell>
              <TableCell className="max-w-[260px] truncate font-mono text-sm">{s.text}</TableCell>
              <TableCell className="text-right font-mono text-sm tabular-nums">
                {(s.confidence * 100).toFixed(0)}%
              </TableCell>
              <TableCell className="text-sm" style={{ color: levelColor[s.severity] }}>{s.severity}</TableCell>
              <TableCell className="font-mono text-sm text-muted-foreground">{s.source}</TableCell>
              <TableCell className="pr-5 text-sm">{treatmentMeta[s.treatment].label}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <p className="px-5 pt-2 text-xs text-muted-foreground sm:hidden">Swipe sideways to see every column →</p>
    </div>
  )
}
