import { useContext } from 'react'
import { HealthContext, type HealthContextValue } from './healthContext'

export function useHealth(): HealthContextValue {
  const ctx = useContext(HealthContext)
  if (!ctx) throw new Error('useHealth must be used inside <HealthProvider>')
  return ctx
}
