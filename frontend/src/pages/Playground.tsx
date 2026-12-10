import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { Check, Clock, Copy, Loader2, ScanSearch, Send, Sparkles, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { PageHeader } from '@/components/layout/PageHeader'
import { Panel } from '@/components/common/Panel'
import { EmptyState } from '@/components/common/EmptyState'
import { ActionBadge } from '@/components/scan/ActionBadge'
import { DetectionsTable } from '@/components/scan/DetectionsTable'
import { HighlightedText } from '@/components/scan/HighlightedText'
import { Legend } from '@/components/scan/Legend'
import { ProtectedText } from '@/components/scan/ProtectedText'
import { RiskMeter } from '@/components/scan/RiskMeter'
import { AssistantReply } from '@/components/chat/ChatTurnView'
import { copyText } from '@/lib/clipboard'
import { api, isOffline } from '@/lib/api'
import { usePageTitle } from '@/hooks/usePageTitle'
import { EXAMPLES } from '@/lib/examples'
import { actionMeta, actionOf, alpha, ease } from '@/lib/theme'
import type { ChatResult, ScanResult } from '@/lib/types'
import { useHealth } from '@/hooks/useHealth'
import { cn } from '@/lib/utils'

type View = 'split' | 'protected'

export default function Playground() {
  const [text, setText] = useState(EXAMPLES[0].text)
  const [result, setResult] = useState<ScanResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [view, setView] = useState<View>('split')
  const [runId, setRunId] = useState(0)
  const [reply, setReply] = useState<ChatResult | null>(null)
  const [sending, setSending] = useState(false)
  const { refresh, localModelMissing } = useHealth()
  const replyRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const resultsRef = useRef<HTMLDivElement>(null)

  // After each scan, bring the results into view (on a 768 px projector they start below the fold).
  useEffect(() => {
    if (runId > 0) resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [runId])
  usePageTitle('Playground')

  const scan = async () => {
    const value = text.trim()
    if (!value || loading) return
    setLoading(true)
    try {
      const r = await api.scan(value)
      setResult(r)
      setReply(null)
      setRunId((n) => n + 1)
    } catch (e) {
      if (isOffline(e)) {
        refresh()
        toast.error('Backend not reachable', { description: 'Start the API, then scan again.' })
      } else {
        toast.error('Scan failed', { description: e instanceof Error ? e.message : String(e) })
      }
    } finally {
      setLoading(false)
    }
  }

  // Send the scanned prompt through the full pipeline (/v1/chat): it is scanned again and protected
  // exactly as shown, then routed by the policy decision.
  const sendToAi = async () => {
    if (!result || sending || result.action === 'BLOCK') return
    setSending(true)
    setReply(null)
    requestAnimationFrame(() => replyRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }))
    try {
      setReply(await api.chat([{ role: 'user', content: result.original }]))
      requestAnimationFrame(() => replyRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }))
    } catch (e) {
      if (isOffline(e)) {
        refresh()
        toast.error('Backend not reachable', { description: 'Start the API, then send again.' })
      } else {
        toast.error('Sending failed', { description: e instanceof Error ? e.message : String(e) })
      }
    } finally {
      setSending(false)
    }
  }

  const pick = (value: string) => {
    setText(value)
    inputRef.current?.focus()
  }

  const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/i.test(navigator.userAgent)

  return (
    <>
      <PageHeader
        eyebrow="Playground"
        title="Scan a prompt"
        description="See exactly what PromptGate finds, how risky it is, what the policy decides, and the text that would actually leave your machine."
      />

      <Panel bodyClassName="p-0" className="mb-6">
        <div className="flex flex-wrap gap-2 border-b border-line px-4 py-3">
          {EXAMPLES.map((ex) => {
            const expected = actionMeta[ex.expected[0]]
            return (
              <button
                key={ex.id}
                type="button"
                onClick={() => pick(ex.text)}
                title={`Expected: ${ex.expected.join(' or ')}`}
                className={cn(
                  'inline-flex h-9 items-center gap-2 rounded-full border px-3.5 text-sm transition-colors',
                  text === ex.text
                    ? 'border-brand/40 bg-brand/10 text-brand'
                    : 'border-line text-muted-foreground hover:border-line-strong hover:text-foreground',
                )}
              >
                <span
                  aria-hidden
                  className="size-2 rounded-full"
                  style={{ background: expected.color, boxShadow: `0 0 0 3px ${alpha(expected.color, 0.18)}` }}
                />
                {ex.label}
              </button>
            )
          })}
        </div>
        <label htmlFor="prompt" className="sr-only">Prompt to scan</label>
        <textarea
          id="prompt"
          ref={inputRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
              e.preventDefault()
              void scan()
            }
          }}
          spellCheck={false}
          rows={6}
          maxLength={20000}
          placeholder="Paste a prompt, e.g. a message with a phone number, a PAN or an API key…"
          className="block min-h-40 w-full resize-y bg-transparent px-5 py-4 pg-reading outline-none placeholder:text-muted-foreground/60 focus-visible:outline-none"
        />
        <div className="flex items-center gap-3 border-t border-line px-4 py-3">
          <span className="font-mono text-sm text-muted-foreground tabular-nums">{text.length} chars</span>
          {text && (
            <Button variant="ghost" size="sm" onClick={() => pick('')} className="text-muted-foreground">
              <X /> Clear
            </Button>
          )}
          <span className="ml-auto hidden text-sm text-muted-foreground sm:inline">
            <kbd className="rounded border border-line bg-surface-2 px-1.5 py-0.5 font-mono">{isMac ? '⌘' : 'Ctrl'}</kbd>
            {' + '}
            <kbd className="rounded border border-line bg-surface-2 px-1.5 py-0.5 font-mono">Enter</kbd>
          </span>
          <Button size="lg" onClick={() => void scan()} disabled={!text.trim() || loading} className="ml-auto sm:ml-0">
            {loading ? <Loader2 className="animate-spin" /> : <ScanSearch />}
            Scan
          </Button>
        </div>
      </Panel>

      <div ref={resultsRef} className="scroll-mt-20" aria-live="polite" aria-busy={loading}>
        <AnimatePresence mode="wait" initial={false}>
          {loading && !result ? (
            <motion.div key="skeleton" exit={{ opacity: 0 }}>
              <ResultsSkeleton />
            </motion.div>
          ) : result ? (
            <motion.div
              key={`result-${runId}`}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: loading ? 0.6 : 1, y: 0 }}
              transition={{ duration: 0.2, ease }}
            >
              <ScanResults
                result={result}
                view={view}
                setView={setView}
                onSend={() => void sendToAi()}
                sending={sending}
              />
              {(sending || reply) && (
                <div ref={replyRef} className="mt-6 scroll-mt-20">
                  <Panel title="AI response" description="Sent through PromptGate: protected and routed exactly as decided above.">
                    {sending || !reply ? (
                      <div className="flex items-center gap-2 text-base text-muted-foreground">
                        <Loader2 className="size-4 animate-spin" />
                        {result.action === 'PRIVATE_ROUTE'
                          ? 'Asking the local model… (on a laptop CPU this can take up to ~25 s)'
                          : 'Waiting for the model…'}
                      </div>
                    ) : (
                      <AssistantReply r={reply} localModelMissing={localModelMissing} />
                    )}
                  </Panel>
                </div>
              )}
            </motion.div>
          ) : (
            <motion.div key="empty" exit={{ opacity: 0 }}>
              <Panel>
                <EmptyState
                  icon={Sparkles}
                  title="Nothing scanned yet"
                  description="Pick an example above or paste your own text, then press Scan. Results appear here: highlights, risk, the policy decision and the protected text."
                />
              </Panel>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </>
  )
}

function ScanResults({
  result, view, setView, onSend, sending,
}: {
  result: ScanResult
  view: View
  setView: (v: View) => void
  onSend: () => void
  sending: boolean
}) {
  const action = actionOf(result.action)
  const nothing = result.spans.length === 0
  const [copied, setCopied] = useState(false)
  // Only ALLOW / SANITIZE text is safe to paste elsewhere. A BLOCK or PRIVATE_ROUTE prompt still holds the
  // secret, so copying it out would defeat the point.
  const canCopy = action === 'ALLOW' || action === 'SANITIZE'
  const copyHint = action === 'BLOCK'
    ? 'Blocked: this text still contains the secret'
    : action === 'PRIVATE_ROUTE' ? 'Private route: this text must stay on this machine' : 'Copy the protected text'

  const copy = async () => {
    if (await copyText(result.protected_text)) {
      setCopied(true)
      toast.success('Protected text copied', { description: 'Safe to paste into any AI tool.' })
      window.setTimeout(() => setCopied(false), 1800)
    } else {
      toast.error('Could not copy', { description: 'Select the text and press Ctrl+C instead.' })
    }
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-[300px_1fr]">
        <Panel title="Risk" bodyClassName="pt-6">
          <RiskMeter score={result.risk_score} level={result.risk_level} />
          <div className="mt-5 flex items-center justify-center gap-1.5 font-mono text-sm text-muted-foreground">
            <Clock className="size-3.5" /> scanned in {result.latency_ms.toFixed(1)} ms
          </div>
        </Panel>

        <Panel title="Decision">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
            <ActionBadge action={action} size="lg" className="self-start" />
            <p className="text-base text-muted-foreground">{actionMeta[action].blurb}</p>
          </div>
          <ul className="mt-5 space-y-2 border-t border-line pt-4">
            {(result.reasons.length ? result.reasons : ['No sensitive entities detected.']).map((r, i) => (
              <motion.li
                key={i}
                initial={{ opacity: 0, x: -4 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: 0.1 + i * 0.05 }}
                className="flex gap-2.5 text-[0.9375rem] leading-relaxed"
              >
                <span className="mt-2.5 size-1.5 shrink-0 rounded-full bg-muted-foreground" />
                <span className="break-words">{r}</span>
              </motion.li>
            ))}
          </ul>
        </Panel>
      </div>

      <Panel
        title="Text"
        description={nothing ? 'No detections, so the text is sent unchanged.' : 'Hover or tap a highlight for details.'}
        actions={
          <Tabs value={view} onValueChange={(v) => setView(v as View)}>
            <TabsList>
              <TabsTrigger value="split">Side by side</TabsTrigger>
              <TabsTrigger value="protected">Protected only</TabsTrigger>
            </TabsList>
          </Tabs>
        }
      >
        <div className={cn('grid gap-5', view === 'split' && 'md:grid-cols-2')}>
          {view === 'split' && (
            <div className="min-w-0">
              <p className="mb-2 pg-eyebrow">Original · stays local</p>
              <div className="rounded-lg border border-line bg-black/20 p-4">
                <HighlightedText text={result.original} spans={result.spans} />
              </div>
            </div>
          )}
          <div className="min-w-0">
            <p className="mb-2 pg-eyebrow">
              {action === 'BLOCK' ? 'Would be sent · blocked, nothing leaves' : action === 'PRIVATE_ROUTE' ? 'Sent to local model only' : 'Sent to cloud model'}
            </p>
            <div className={cn('rounded-lg border bg-black/20 p-4', action === 'BLOCK' ? 'border-act-block/25 opacity-70' : 'border-line')}>
              <ProtectedText original={result.original} protectedText={result.protected_text} spans={result.spans} />
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <Button variant="outline" className="border-line" onClick={() => void copy()} disabled={!canCopy} title={copyHint}>
                {copied ? <Check className="text-brand" /> : <Copy />}
                {copied ? 'Copied' : 'Copy protected text'}
              </Button>
              <Button onClick={onSend} disabled={action === 'BLOCK' || sending} title={action === 'BLOCK' ? 'Blocked: nothing can be sent' : undefined}>
                {sending ? <Loader2 className="animate-spin" /> : <Send />}
                {action === 'PRIVATE_ROUTE' ? 'Send to local AI' : 'Send to AI'}
              </Button>
              {!canCopy && (
                <span className="text-sm text-muted-foreground">
                  {action === 'BLOCK' ? 'Blocked: nothing can be copied or sent.' : 'Contains a secret, so it can only go to the local model.'}
                </span>
              )}
            </div>
          </div>
        </div>
        <div className="mt-5 border-t border-line pt-4">
          <Legend />
        </div>
      </Panel>

      <Panel title="Detections" description={`${result.spans.length} span${result.spans.length === 1 ? '' : 's'} found`}>
        {nothing ? (
          <p className="text-base text-muted-foreground">Nothing sensitive was found in this prompt.</p>
        ) : (
          <DetectionsTable spans={result.spans} />
        )}
      </Panel>
    </div>
  )
}

function ResultsSkeleton() {
  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-[300px_1fr]">
        <Skeleton className="h-[290px] rounded-xl" />
        <Skeleton className="h-[290px] rounded-xl" />
      </div>
      <Skeleton className="h-[320px] rounded-xl" />
      <Skeleton className="h-[240px] rounded-xl" />
    </div>
  )
}
