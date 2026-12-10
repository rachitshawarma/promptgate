import { createContext } from 'react'
import type { Health } from '@/lib/types'

export type HealthState = 'checking' | 'ok' | 'degraded' | 'offline'

export interface HealthNote {
  label: string
  detail: string
  ok: boolean
}

export interface HealthContextValue {
  health: Health | null
  state: HealthState
  notes: HealthNote[]
  /** The router will not use Ollama right now (not running, or demo mode): private route uses the fallback. */
  localModelMissing: boolean
  refresh: () => void
}

export const HealthContext = createContext<HealthContextValue | null>(null)

export function describe(h: Health): HealthNote[] {
  return [
    {
      label: 'NER model',
      ok: h.ner.loaded,
      detail: h.ner.loaded ? `${h.ner.model} loaded` : 'not loaded — gazetteer-only name detection',
    },
    {
      label: 'Cloud model',
      ok: h.gemini.active,
      detail: h.demo_mode
        ? 'demo mode — mock replies'
        : h.gemini.configured ? `Gemini (${h.gemini.model})` : 'no Gemini key — mock replies',
    },
    {
      label: 'Local model',
      ok: h.ollama.active,
      detail: h.demo_mode
        ? 'demo mode — private route uses the local fallback reply'
        : h.ollama.reachable
          ? `Ollama (${h.ollama.model})`
          : 'Ollama not running — private route uses the local fallback reply',
    },
    {
      label: 'Policy',
      ok: h.policy.valid,
      detail: h.policy.valid ? 'policies.yaml valid' : 'policies.yaml invalid — using defaults',
    },
  ]
}
