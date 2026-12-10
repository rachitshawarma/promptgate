import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { ArrowUp, MessageSquareDashed, SquarePen } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { PageHeader } from '@/components/layout/PageHeader'
import { EmptyState } from '@/components/common/EmptyState'
import { ChatTurnView, type ChatTurn } from '@/components/chat/ChatTurnView'
import { useHealth } from '@/hooks/useHealth'
import { api, isOffline } from '@/lib/api'
import { usePageTitle } from '@/hooks/usePageTitle'
import { CHAT_SUGGESTIONS } from '@/lib/examples'
import type { ChatMessage } from '@/lib/types'

const HISTORY_TURNS = 6

/**
 * Conversation context sent with each message: only earlier turns that went to the cloud
 * (ALLOW / SANITIZE). Blocked and private-route content is never re-sent.
 */
function historyFor(turns: ChatTurn[], uptoId: number): ChatMessage[] {
  const out: ChatMessage[] = []
  const prior = turns.filter((t) => t.id < uptoId && t.status === 'done' && t.result)
  for (const t of prior.slice(-HISTORY_TURNS)) {
    const a = t.result!.action
    if (a !== 'ALLOW' && a !== 'SANITIZE') continue
    out.push({ role: 'user', content: t.text })
    const reply = t.result!.restored_reply ?? t.result!.reply
    if (reply) out.push({ role: 'assistant', content: reply })
  }
  return out
}

export default function Chat() {
  const [turns, setTurns] = useState<ChatTurn[]>([])
  const [draft, setDraft] = useState('')
  const nextId = useRef(1)
  const endRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const { refresh, localModelMissing, health } = useHealth()
  const busy = turns.some((t) => t.status === 'pending')
  usePageTitle('Chat')

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [turns])

  const run = async (turn: ChatTurn, all: ChatTurn[]) => {
    const messages = [...historyFor(all, turn.id), { role: 'user' as const, content: turn.text }]
    try {
      const result = await api.chat(messages)
      setTurns((ts) => ts.map((t) => (t.id === turn.id ? { ...t, status: 'done', result } : t)))
    } catch (e) {
      const offline = isOffline(e)
      if (offline) refresh()
      const msg = offline ? 'Backend not reachable' : e instanceof Error ? e.message : 'Request failed'
      toast.error(offline ? 'Backend not reachable' : 'Message failed', {
        description: offline ? 'Start the API, then press Retry on the message.' : msg,
      })
      setTurns((ts) => ts.map((t) => (t.id === turn.id ? { ...t, status: 'error', error: msg } : t)))
    }
  }

  const send = (text: string) => {
    const value = text.trim()
    if (!value || busy) return
    const turn: ChatTurn = { id: nextId.current++, text: value, status: 'pending' }
    const all = [...turns, turn]
    setTurns(all)
    setDraft('')
    void run(turn, all)
  }

  const retry = (turn: ChatTurn) => {
    if (busy) return
    const pending: ChatTurn = { ...turn, status: 'pending', error: undefined }
    const all = turns.map((t) => (t.id === turn.id ? pending : t))
    setTurns(all)
    void run(pending, all)
  }

  const reset = () => {
    setTurns([])
    setDraft('')
    inputRef.current?.focus()
  }

  const cloudNote = health
    ? health.demo_mode
      ? 'Demo mode: replies are built-in mocks.'
      : health.gemini.configured ? `Cloud: Gemini (${health.gemini.model})` : 'No Gemini key: cloud replies are built-in mocks.'
    : null

  return (
    <>
      <PageHeader
        eyebrow="Chat"
        title="Protected chat"
        description="Talk to an LLM through PromptGate. Every message is scanned first. Click a message's badge to see exactly what was sent."
        actions={
          <Button variant="outline" size="sm" className="border-line" onClick={reset} disabled={!turns.length}>
            <SquarePen /> New chat
          </Button>
        }
      />

      <div className="pg-card flex min-h-[60vh] flex-col">
        <div className="flex-1 px-4 py-6 sm:px-6">
          {turns.length === 0 ? (
            <EmptyState
              icon={MessageSquareDashed}
              title="Start a conversation"
              description="Try one of these, or write your own. Sensitive values are protected before the model sees them, and restored in the reply."
            >
              <div className="grid gap-2">
                {CHAT_SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => send(s)}
                    className="rounded-lg border border-line bg-surface-2/60 px-4 py-3 text-left text-base text-muted-foreground transition-colors hover:border-line-strong hover:text-foreground"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </EmptyState>
          ) : (
            <ol className="space-y-8" aria-live="polite">
              {turns.map((t) => (
                <ChatTurnView key={t.id} turn={t} onRetry={retry} localModelMissing={localModelMissing} />
              ))}
            </ol>
          )}
          <div ref={endRef} />
        </div>

        <form
          className="sticky bottom-0 rounded-b-xl border-t border-line bg-surface/95 p-3 backdrop-blur sm:p-4"
          onSubmit={(e) => {
            e.preventDefault()
            send(draft)
          }}
        >
          <div className="flex items-end gap-2 rounded-xl border border-line bg-black/20 p-2 focus-within:border-brand/50">
            <label htmlFor="chat-input" className="sr-only">Message</label>
            <textarea
              id="chat-input"
              ref={inputRef}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault()
                  send(draft)
                }
              }}
              rows={1}
              maxLength={20000}
              placeholder="Message PromptGate…"
              className="max-h-40 min-h-9 flex-1 resize-none bg-transparent px-2 py-1.5 text-base outline-none placeholder:text-muted-foreground/60 focus-visible:outline-none [field-sizing:content]"
            />
            <Button type="submit" size="icon" disabled={!draft.trim() || busy} aria-label="Send">
              <ArrowUp />
            </Button>
          </div>
          <p className="mt-2 px-1 text-sm text-muted-foreground">
            Enter to send · Shift+Enter for a new line{cloudNote ? ` · ${cloudNote}` : ''}
          </p>
        </form>
      </div>
    </>
  )
}
