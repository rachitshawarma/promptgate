import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { cleanSpans } from '@/lib/segments'
import { entityColor, levelColor, treatmentMeta } from '@/lib/theme'
import type { Span } from '@/lib/types'

export function DetectionsTable({ spans }: { spans: Span[] }) {
  const rows = cleanSpans(spans)
  return (
    <div className="-mx-5 overflow-x-auto">
      <Table className="min-w-[640px]">
        <TableHeader>
          <TableRow className="border-line hover:bg-transparent">
            <TableHead className="pl-5">Type</TableHead>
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
              <TableCell className="pl-5">
                <span className="inline-flex items-center gap-2 font-mono text-xs" style={{ color: entityColor(s.type) }}>
                  <span className="size-1.5 rounded-full" style={{ background: entityColor(s.type) }} />
                  {s.type}
                </span>
              </TableCell>
              <TableCell className="max-w-[220px] truncate font-mono text-xs">{s.text}</TableCell>
              <TableCell className="text-right font-mono text-xs tabular-nums">
                {(s.confidence * 100).toFixed(0)}%
              </TableCell>
              <TableCell className="text-xs" style={{ color: levelColor[s.severity] }}>{s.severity}</TableCell>
              <TableCell className="font-mono text-xs text-muted-foreground">{s.source}</TableCell>
              <TableCell className="pr-5 text-xs">{treatmentMeta[s.treatment].label}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
