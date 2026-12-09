import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '@/lib/api'
import type { Health } from '@/lib/types'
import { describe, HealthContext, type HealthContextValue, type HealthState } from './healthContext'

/** Polls GET /health every 15 s and shares the result with the whole app. */
export function HealthProvider({ children }: { children: ReactNode }) {
  const [health, setHealth] = useState<Health | null>(null)
  const [state, setState] = useState<HealthState>('checking')

  const refresh = useCallback(() => {
    api
      .health()
      .then((h) => {
        setHealth(h)
        setState(describe(h).every((n) => n.ok) ? 'ok' : 'degraded')
      })
      .catch(() => {
        setHealth(null)
        setState('offline')
      })
  }, [])

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, 15_000)
    return () => clearInterval(id)
  }, [refresh])

  const value = useMemo<HealthContextValue>(
    () => ({
      health,
      state,
      notes: health ? describe(health) : [],
      localModelMissing: health ? !health.ollama.reachable : true,
      refresh,
    }),
    [health, state, refresh],
  )

  return <HealthContext.Provider value={value}>{children}</HealthContext.Provider>
}
