export const API_BASE: string =
  import.meta.env.VITE_API_BASE ?? 'http://localhost:8000'

export interface Health {
  status: string
  ner: { loaded: boolean; model: string; error?: string | null }
  gemini: { configured: boolean }
  ollama: { reachable: boolean; model: string }
  demo_mode: boolean
}

export async function getHealth(): Promise<Health> {
  const res = await fetch(`${API_BASE}/health`)
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return (await res.json()) as Health
}
