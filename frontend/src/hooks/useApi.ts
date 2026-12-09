import { useCallback, useEffect, useRef, useState } from 'react'

export interface ApiState<T> {
  data: T | null
  error: unknown
  loading: boolean
  reload: () => void
}

/**
 * Runs `fn` on mount and on reload(). `fn` must be stable (a module-level function).
 * Keeps the last good data while reloading; stale responses are ignored.
 */
export function useApi<T>(fn: () => Promise<T>): ApiState<T> {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [loading, setLoading] = useState(true)
  const latest = useRef(0)

  const load = useCallback(
    (alive: () => boolean) => {
      const id = ++latest.current
      const current = () => alive() && id === latest.current
      fn()
        .then((d) => {
          if (!current()) return
          setData(d)
          setError(null)
        })
        .catch((e: unknown) => {
          if (current()) setError(e)
        })
        .finally(() => {
          if (current()) setLoading(false)
        })
    },
    [fn],
  )

  useEffect(() => {
    let alive = true
    load(() => alive)
    return () => {
      alive = false
    }
  }, [load])

  const reload = useCallback(() => {
    setLoading(true)
    load(() => true)
  }, [load])

  return { data, error, loading, reload }
}
