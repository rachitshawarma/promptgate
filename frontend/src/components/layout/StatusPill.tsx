import { CheckCircle2, CircleDashed, Info } from 'lucide-react'
import { useState } from 'react'
import { HoverCard, HoverCardContent, HoverCardTrigger } from '@/components/ui/hover-card'
import { useHealth } from '@/hooks/useHealth'
import { cn } from '@/lib/utils'

const LABEL = {
  checking: 'Checking…',
  ok: 'All systems ready',
  degraded: 'Running · fallback mode',
  offline: 'Backend offline',
} as const

const DOT = {
  checking: 'bg-muted-foreground',
  ok: 'bg-ok',
  degraded: 'bg-warn',
  offline: 'bg-muted-foreground/60',
} as const

export function StatusPill({ compact = false }: { compact?: boolean }) {
  const { state, notes, health } = useHealth()
  const [open, setOpen] = useState(false)

  return (
    // HoverCard + click toggle: opens on hover on a laptop and on tap on a phone.
    <HoverCard open={open} onOpenChange={setOpen} openDelay={100} closeDelay={80}>
      <HoverCardTrigger asChild onClick={() => setOpen((o) => !o)}>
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
      </HoverCardTrigger>
      <HoverCardContent side="bottom" align="end" className="w-80 border border-line bg-popover p-0 text-sm">
        <div className="space-y-2 p-3 text-left">
          {state === 'offline' && <p>The API is not responding.</p>}
          {health?.demo_mode && (
            <p className="rounded-md border border-warn/25 bg-warn/10 px-2 py-1 text-warn">
              Demo mode: works offline, every reply is a built-in mock.
            </p>
          )}
          {state === 'checking' && <p>Contacting the API…</p>}
          {notes.map((n) => (
            <div key={n.label} className="flex items-start gap-2">
              {n.ok ? (
                <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-ok" />
              ) : n.label === 'Local model' ? (
                <Info className="mt-0.5 size-4 shrink-0 text-warn" />
              ) : (
                <CircleDashed className="mt-0.5 size-4 shrink-0 text-warn" />
              )}
              <span>
                <span className="font-medium">{n.label}:</span>{' '}
                <span className="opacity-80">{n.detail}</span>
              </span>
            </div>
          ))}
        </div>
      </HoverCardContent>
    </HoverCard>
  )
}
