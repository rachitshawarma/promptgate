import { AnimatePresence, motion } from 'framer-motion'
import { useMemo, useState } from 'react'
import { Ban, ChevronDown, Cloud, FlaskConical, HardDrive, Loader2, RotateCcw, type LucideIcon } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ActionBadge } from '@/components/scan/ActionBadge'
import { HighlightedText } from '@/components/scan/HighlightedText'
import { Legend } from '@/components/scan/Legend'
import { PlaceholderText, ProtectedText } from '@/components/scan/ProtectedText'
import { LogoMark } from '@/components/layout/Logo'
import { tailView } from '@/lib/segments'
import { actionMeta, actionOf, alpha, levelColor } from '@/lib/theme'
import type { ChatResult } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Markdown } from './Markdown'

export interface ChatTurn {
  id: number
  text: string
  status: 'pending' | 'done' | 'error'
  result?: ChatResult
  error?: string
}

const ROUTE_ICON: Record<string, LucideIcon> = { gemini: Cloud, ollama: HardDrive, mock: FlaskConical }

function SentDetails({ turn }: { turn: ChatTurn }) {
  const r = turn.result!
  const view = useMemo(
    () => tailView(r.original, r.protected_text, r.spans, r.original.length - turn.text.length),
    [r, turn.text],
  )
  const blocked = r.action === 'BLOCK'
  return (
    <div className="mt-2 w-full space-y-3 rounded-xl border border-line bg-surface p-4 text-left">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-[11px] text-muted-foreground">
        <span>risk <span style={{ color: levelColor[r.risk_level] }}>{r.risk_score.toFixed(2)} {r.risk_level}</span></span>
        <span>{r.spans.length} detection{r.spans.length === 1 ? '' : 's'}</span>
        <span>scan {r.latency_ms.toFixed(1)} ms</span>
        {r.llm_latency_ms != null && <span>model {Math.round(r.llm_latency_ms)} ms</span>}
      </div>
      <div>
        <p className="mb-1.5 font-mono text-[10.5px] tracking-[0.14em] text-muted-foreground uppercase">Your message</p>
        <div className="rounded-lg border border-line bg-black/20 p-3">
          {view ? <HighlightedText text={view.original} spans={view.spans} /> : <p className="font-mono text-[13px] whitespace-pre-wrap">{turn.text}</p>}
        </div>
      </div>
      <div>
        <p className="mb-1.5 font-mono text-[10.5px] tracking-[0.14em] text-muted-foreground uppercase">
          {blocked ? 'Nothing was sent' : r.action === 'PRIVATE_ROUTE' ? 'Sent to the local route' : 'Actually sent to the cloud'}
        </p>
        <div className="rounded-lg border border-line bg-black/20 p-3">
          {blocked ? (
            <p className="text-sm text-muted-foreground">The prompt was blocked on this machine.</p>
          ) : view ? (
            <ProtectedText original={view.original} protectedText={view.protectedText} spans={view.spans} />
          ) : (
            <p className="font-mono text-[13px] leading-7 whitespace-pre-wrap"><PlaceholderText text={r.sent_text ?? ''} /></p>
          )}
        </div>
      </div>
      <Legend />
    </div>
  )
}

function AssistantReply({ r, localModelMissing }: { r: ChatResult; localModelMissing: boolean }) {
  const action = actionOf(r.action)

  if (action === 'BLOCK') {
    const color = actionMeta.BLOCK.color
    return (
      <div className="rounded-xl border p-4" style={{ borderColor: alpha(color, 0.25), background: alpha(color, 0.05) }}>
        <div className="flex items-center gap-2 text-sm font-medium">
          <Ban className="size-4" style={{ color }} /> This message was kept on your machine
        </div>
        <p className="mt-1.5 text-sm text-muted-foreground">
          PromptGate's policy blocks it from reaching any model, so there is no reply. Remove the sensitive value
          (or mask it yourself) and send again.
        </p>
        {r.reasons.length > 0 && (
          <ul className="mt-3 space-y-1 text-xs text-muted-foreground">
            {r.reasons.map((reason, i) => <li key={i}>· {reason}</li>)}
          </ul>
        )}
      </div>
    )
  }

  const Icon = ROUTE_ICON[r.route] ?? FlaskConical
  const privatePreview = action === 'PRIVATE_ROUTE' && r.route === 'mock'
  const privColor = actionMeta.PRIVATE_ROUTE.color

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex h-6 items-center gap-1.5 rounded-full border border-line bg-surface-2 px-2.5 font-mono text-[11px] text-muted-foreground">
          <Icon className="size-3" />
          {r.route}
          {r.model && <span className="opacity-70">· {r.model}</span>}
        </span>
        {privatePreview && (
          <span
            className="inline-flex min-h-6 items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px]"
            style={{ color: privColor, borderColor: alpha(privColor, 0.35), background: alpha(privColor, 0.08) }}
          >
            <HardDrive className="size-3 shrink-0" />
            Private route ({localModelMissing ? 'local model not connected' : 'local model unavailable'} — showing architecture preview)
          </span>
        )}
        {!privatePreview && r.route === 'mock' && (
          <span className="text-[11px] text-muted-foreground" title={r.fallback_reason ?? undefined}>
            {r.fallback_reason
              ? 'Preview reply · cloud model did not respond (hover for details)'
              : 'Preview reply · no cloud model configured'}
          </span>
        )}
      </div>
      <div className="rounded-xl border border-line bg-surface/80 px-4 py-3">
        <Markdown text={r.restored_reply ?? r.reply ?? ''} />
      </div>
    </div>
  )
}

export function ChatTurnView({
  turn, onRetry, localModelMissing,
}: {
  turn: ChatTurn
  onRetry: (turn: ChatTurn) => void
  localModelMissing: boolean
}) {
  const [open, setOpen] = useState(false)
  const r = turn.result

  return (
    <motion.li initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }} className="space-y-4">
      <div className="flex flex-col items-end">
        <div className="max-w-[88%] rounded-2xl rounded-br-md bg-surface-2 px-4 py-2.5 text-sm whitespace-pre-wrap break-words ring-1 ring-line sm:max-w-[75%]">
          {turn.text}
        </div>
        <div className="mt-1.5 flex items-center gap-2">
          {turn.status === 'pending' && (
            <span className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
              <Loader2 className="size-3 animate-spin" /> Scanning & routing…
            </span>
          )}
          {turn.status === 'error' && (
            <>
              <span className="text-[11px] text-destructive">{turn.error ?? 'Not sent'}</span>
              <Button size="xs" variant="outline" onClick={() => onRetry(turn)}>
                <RotateCcw /> Retry
              </Button>
            </>
          )}
          {r && (
            <button
              type="button"
              onClick={() => setOpen((v) => !v)}
              aria-expanded={open}
              className="inline-flex items-center gap-1 rounded-full outline-none focus-visible:ring-2 focus-visible:ring-brand"
              title="Show what was actually sent"
            >
              <ActionBadge action={r.action} />
              <ChevronDown className={cn('size-3.5 text-muted-foreground transition-transform', open && 'rotate-180')} />
            </button>
          )}
        </div>
        <AnimatePresence initial={false}>
          {open && r && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.2 }}
              className="w-full overflow-hidden sm:max-w-[75%]"
            >
              <SentDetails turn={turn} />
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {r && (
        <div className="flex gap-3">
          <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg border border-brand/25 bg-brand/10 text-brand">
            <LogoMark className="size-4" />
          </span>
          <div className="min-w-0 flex-1">
            <AssistantReply r={r} localModelMissing={localModelMissing} />
          </div>
        </div>
      )}
    </motion.li>
  )
}
