import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Slider } from '@/components/ui/slider'
import { actionMeta, entityColor, entityLabel, levelColor } from '@/lib/theme'
import { ACTIONS, SEVERITIES, type Action, type EntityPolicy, type Severity } from '@/lib/types'

export function EntityRow({
  type, value, onChange,
}: {
  type: string
  value: EntityPolicy
  onChange: (next: EntityPolicy) => void
}) {
  const color = entityColor(type)
  const epsMax = Math.max(10, value.epsilon)
  const id = `eps-${type}`

  return (
    <div className="grid grid-cols-2 items-center gap-x-4 gap-y-3 border-b border-line py-3.5 last:border-b-0 md:grid-cols-[180px_150px_170px_1fr]">
      <div className="col-span-2 min-w-0 md:col-span-1">
        <p className="font-mono text-xs font-medium" style={{ color }}>{type}</p>
        <p className="text-xs text-muted-foreground">
          {entityLabel[type] ?? type}
          {value.min_confidence != null && <> · ≥ {Math.round(value.min_confidence * 100)}% conf.</>}
        </p>
      </div>

      <Select value={value.severity} onValueChange={(v) => onChange({ ...value, severity: v as Severity })}>
        <SelectTrigger className="w-full border-line" aria-label={`${type} severity`}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {SEVERITIES.map((s) => (
            <SelectItem key={s} value={s}>
              <span className="size-1.5 rounded-full" style={{ background: levelColor[s] }} />
              {s}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <Select value={value.action} onValueChange={(v) => onChange({ ...value, action: v as Action })}>
        <SelectTrigger className="w-full border-line" aria-label={`${type} action`}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {ACTIONS.map((a) => (
            <SelectItem key={a} value={a}>
              <span className="size-1.5 rounded-full" style={{ background: actionMeta[a].color }} />
              {actionMeta[a].label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <div className="col-span-2 flex items-center gap-3 md:col-span-1">
        <label htmlFor={id} className="shrink-0 font-mono text-[11px] text-muted-foreground">ε</label>
        <Slider
          id={id}
          aria-label={`${type} epsilon`}
          min={0.1}
          max={epsMax}
          step={0.1}
          value={[value.epsilon]}
          onValueChange={([v]) => onChange({ ...value, epsilon: Math.round(v * 10) / 10 })}
        />
        <span className="w-9 shrink-0 text-right font-mono text-xs tabular-nums">{value.epsilon.toFixed(1)}</span>
      </div>
    </div>
  )
}
