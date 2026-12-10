import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api } from '@/lib/api'
import type { Health } from '@/lib/types'
import { describe, HealthContext, type HealthContextValue, type HealthState } from './healthContext'

const POLL_MS = 15_000

/** Polls GET /health every 15 s and shares the result with the whole app.
 *  One failed poll after a good one is ignored (a blip must not flash the offline banner). */
export function HealthProvider({ children }: { children: ReactNode }) {
  const [health, setHealth] = useState<Health | null>(null)
  const [state, setState] = useState<HealthState>('checking')
  const seq = useRef(0)
  const failures = useRef(0)
  const stateRef = useRef<HealthState>('checking')
  useEffect(() => {
    stateRef.current = state
  }, [state])

  const refresh = useCallback(function poll() {
    const id = ++seq.current
    api
      .health()
      .then((h) => {
        if (id !== seq.current) return // a newer request already answered
        failures.current = 0
        setHealth(h)
        setState(describe(h).every((n) => n.ok) ? 'ok' : 'degraded')
      })
      .catch(() => {
        if (id !== seq.current) return
        failures.current += 1
        const wasUp = stateRef.current === 'ok' || stateRef.current === 'degraded'
        if (wasUp && failures.current < 2) {
          window.setTimeout(poll, 2_000) // confirm quickly instead of waiting a full poll
          return
        }
        setHealth(null)
        setState('offline')
      })
  }, [])

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, POLL_MS)
    return () => clearInterval(id)
  }, [refresh])

  const value = useMemo<HealthContextValue>(
    () => ({
      health,
      state,
      notes: health ? describe(health) : [],
      localModelMissing: health ? !health.ollama.active : true,
      refresh,
    }),
    [health, state, refresh],
  )

  return <HealthContext.Provider value={value}>{children}</HealthContext.Provider>
}
