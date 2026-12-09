import { alpha, colors, groupMeta, type EntityGroup } from '@/lib/theme'

/** Entity-group colours + treatment styles, shown wherever highlighted text appears. */
export function Legend() {
  const groups = Object.entries(groupMeta) as [EntityGroup, { label: string; color: string }][]
  const grey = 'rgba(255,255,255,0.45)'

  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-[11px] text-muted-foreground">
      {groups.map(([key, g]) => (
        <span key={key} className="inline-flex items-center gap-1.5">
          <span className="size-2 rounded-full" style={{ background: g.color }} />
          {g.label}
        </span>
      ))}
      <span className="hidden h-3 w-px bg-line sm:block" />
      <span className="inline-flex items-center gap-1.5">
        <span
          className="rounded-[4px] border px-1 font-mono text-[10px] leading-4"
          style={{ borderColor: grey, background: 'rgba(255,255,255,0.08)', color: '#cfd2d8' }}
        >
          [X_1]
        </span>
        Redacted
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="font-mono text-[11px]" style={{ borderBottom: `2px dashed ${grey}` }}>
          a<span className="rounded-[2px]" style={{ background: alpha(colors.ldp, 0.28), color: '#ddd3ff' }}>q</span>c
        </span>
        Perturbed (LDP)
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="font-mono text-[11px]" style={{ borderBottom: '2px dotted rgba(255,255,255,0.28)' }}>
          abc
        </span>
        Kept
      </span>
    </div>
  )
}
