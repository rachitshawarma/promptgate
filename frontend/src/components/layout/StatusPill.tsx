import { CheckCircle2, CircleDashed, Info } from 'lucide-react'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { useHealth } from '@/hooks/useHealth'
import { cn } from '@/lib/utils'

const LABEL = {
  checking: 'Checking…',
  ok: 'All systems ready',
  degraded: 'Running · preview mode',
  offline: 'Backend offline',
} as const

const DOT = {
  checking: 'bg-muted-foreground',
  ok: 'bg-ok',
  degraded: 'bg-warn',
  offline: 'bg-muted-foreground/60',
} as const

export function StatusPill({ compact = false }: { compact?: boolean }) {
  const { state, notes } = useHealth()

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          aria-label={`Backend status: ${LABEL[state]}`}
          className={cn(
            'inline-flex h-8 items-center gap-2 rounded-full border border-line bg-surface/70 px-3 text-xs text-muted-foreground transition-colors hover:text-foreground',
            state === 'degraded' && 'border-warn/25',
            state === 'ok' && 'border-ok/25',
          )}
        >
          <span className="relative flex size-2">
            {state === 'ok' && (
              <span className="absolute inline-flex size-full animate-ping rounded-full bg-ok opacity-40" />
            )}
            <span className={cn('relative inline-flex size-2 rounded-full', DOT[state])} />
          </span>
          {!compact && <span className="whitespace-nowrap">{LABEL[state]}</span>}
        </button>
      </TooltipTrigger>
      <TooltipContent side="bottom" align="end" className="max-w-xs p-0">
        <div className="space-y-2 p-3 text-left">
          {state === 'offline' && <p>The API at port 8000 is not responding.</p>}
          {state === 'checking' && <p>Contacting the API…</p>}
          {notes.map((n) => (
            <div key={n.label} className="flex items-start gap-2">
              {n.ok ? (
                <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-ok" />
              ) : n.label === 'Local model' ? (
                <Info className="mt-0.5 size-3.5 shrink-0 text-warn" />
              ) : (
                <CircleDashed className="mt-0.5 size-3.5 shrink-0 text-warn" />
              )}
              <span>
                <span className="font-medium">{n.label}:</span>{' '}
                <span className="opacity-80">{n.detail}</span>
              </span>
            </div>
          ))}
        </div>
      </TooltipContent>
    </Tooltip>
  )
}
