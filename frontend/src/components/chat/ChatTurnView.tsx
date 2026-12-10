import { AnimatePresence, motion } from 'framer-motion'
import { useMemo, useState } from 'react'
import { Ban, ChevronDown, Loader2, RotateCcw, ShieldCheck } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ActionBadge } from '@/components/scan/ActionBadge'
import { HighlightedText } from '@/components/scan/HighlightedText'
import { Legend } from '@/components/scan/Legend'
import { PlaceholderText, ProtectedText } from '@/components/scan/ProtectedText'
import { LogoMark } from '@/components/layout/Logo'
import { PlaceholderChip } from '@/components/scan/PlaceholderChip'
import { restoreMap, tailView } from '@/lib/segments'
import { actionMeta, actionOf, alpha, levelColor } from '@/lib/theme'
import type { ChatResult } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Markdown } from './Markdown'
import { RouteBadge } from './RouteBadge'

export interface ChatTurn {
  id: number
  text: string
  status: 'pending' | 'done' | 'error'
  result?: ChatResult
  error?: string
}

function SentDetails({ turn }: { turn: ChatTurn }) {
  const r = turn.result!
  const view = useMemo(
    () => tailView(r.original, r.protected_text, r.spans, r.original.length - turn.text.length),
    [r, turn.text],
  )
  const blocked = r.action === 'BLOCK'
  return (
    <div className="mt-2 w-full space-y-3 rounded-xl border border-line bg-surface p-4 text-left">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-sm text-muted-foreground">
        <span>risk <span style={{ color: levelColor[r.risk_level] }}>{r.risk_score.toFixed(2)} {r.risk_level}</span></span>
        <span>{r.spans.length} detection{r.spans.length === 1 ? '' : 's'}</span>
        <span>scan {r.latency_ms.toFixed(1)} ms</span>
        {r.llm_latency_ms != null && <span>model {Math.round(r.llm_latency_ms)} ms</span>}
      </div>
      <div>
        <p className="mb-1.5 pg-eyebrow">Your message</p>
        <div className="rounded-lg border border-line bg-black/20 p-3">
          {view ? <HighlightedText text={view.original} spans={view.spans} /> : <p className="pg-reading whitespace-pre-wrap">{turn.text}</p>}
        </div>
      </div>
      <div>
        <p className="mb-1.5 pg-eyebrow">
          {blocked ? 'Nothing was sent' : r.action === 'PRIVATE_ROUTE' ? 'Sent to the local route' : 'Actually sent to the cloud'}
        </p>
        <div className="rounded-lg border border-line bg-black/20 p-3">
          {blocked ? (
            <p className="text-base text-muted-foreground">The prompt was blocked on this machine.</p>
          ) : view ? (
            <ProtectedText original={view.original} protectedText={view.protectedText} spans={view.spans} />
          ) : (
            <p className="pg-reading whitespace-pre-wrap"><PlaceholderText text={r.sent_text ?? ''} /></p>
          )}
        </div>
        {r.system_note && (
          <p className="mt-2 text-sm text-muted-foreground">
            <span className="pg-eyebrow mr-2">+ system note</span>
            {r.system_note}
          </p>
        )}
      </div>
      <Legend />
    </div>
  )
}

export function AssistantReply({ r, localModelMissing }: { r: ChatResult; localModelMissing: boolean }) {
  const action = actionOf(r.action)

  if (action === 'BLOCK') {
    const color = actionMeta.BLOCK.color
    return (
      <div className="rounded-xl border p-4" style={{ borderColor: alpha(color, 0.25), background: alpha(color, 0.05) }}>
        <div className="flex items-center gap-2 text-base font-medium">
          <Ban className="size-5" style={{ color }} /> Blocked · this message never left your machine
        </div>
        <p className="mt-1.5 text-[0.9375rem] text-muted-foreground">
          PromptGate's policy blocks it from reaching any model, so there is no reply. Remove the sensitive value
          (or mask it yourself) and send again.
        </p>
        {r.reasons.length > 0 && (
          <ul className="mt-3 space-y-1 text-sm text-muted-foreground">
            {r.reasons.map((reason, i) => <li key={i}>· {reason}</li>)}
          </ul>
        )}
      </div>
    )
  }

  return <ReplyBody r={r} localModelMissing={localModelMissing} />
}

/** The reply with restored values marked, plus a switch to see exactly what the model wrote. */
function ReplyBody({ r, localModelMissing }: { r: ChatResult; localModelMissing: boolean }) {
  const [raw, setRaw] = useState(false)
  const reply = r.reply ?? ''
  const restore = useMemo(() => restoreMap(r.original, r.protected_text, r.spans), [r])
  const used = useMemo(
    () => [...new Set(reply.match(/\[[A-Z_]+_\d+\]/g) ?? [])].filter((ph) => ph in restore),
    [reply, restore],
  )
  const aligned = used.length > 0

  return (
    <div className="space-y-2">
      <RouteBadge r={r} localModelMissing={localModelMissing} />
      {aligned && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm text-muted-foreground">
          <ShieldCheck className="size-4 shrink-0 text-brand" />
          <span>
            The model only saw {used.map((ph, i) => (
              <span key={ph}>{i > 0 && ', '}<PlaceholderChip text={ph} /></span>
            ))}. {raw ? 'This is its reply exactly as received.' : used.length === 1 ? 'The real value was put back on this device.' : 'The real values were put back on this device.'}
          </span>
          <button
            type="button"
            onClick={() => setRaw((v) => !v)}
            aria-pressed={raw}
            className="rounded-md border border-line px-2 py-0.5 text-sm text-foreground transition-colors hover:border-line-strong"
          >
            {raw ? 'Show restored reply' : "Show the model's raw reply"}
          </button>
        </div>
      )}
      <div className="rounded-xl border border-line bg-surface/80 px-4 py-3">
        {aligned ? (
          <Markdown text={reply} restore={raw ? undefined : restore} raw={raw} />
        ) : (
          <Markdown text={r.restored_reply ?? reply} />
        )}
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
        <div className="max-w-[88%] rounded-2xl rounded-br-md bg-surface-2 px-4 py-2.5 text-base whitespace-pre-wrap break-words ring-1 ring-line sm:max-w-[75%]">
          {turn.text}
        </div>
        <div className="mt-1.5 flex items-center gap-2">
          {turn.status === 'pending' && (
            <span className="inline-flex items-center gap-1.5 text-sm text-muted-foreground">
              <Loader2 className="size-3.5 animate-spin" /> Scanning & routing…
            </span>
          )}
          {turn.status === 'error' && (
            <>
              <span className="text-sm text-destructive">{turn.error ?? 'Not sent'}</span>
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
