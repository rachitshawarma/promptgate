// Types mirror backend/app/schemas.py, audit.py and policy.py exactly.

export type Action = 'ALLOW' | 'SANITIZE' | 'PRIVATE_ROUTE' | 'BLOCK'
export type Severity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
export type RiskLevel = Severity
export type Treatment = 'redacted' | 'perturbed' | 'kept'
export type Route = 'gemini' | 'ollama' | 'mock' | 'none'

export const ENTITY_TYPES = [
  'AADHAAR', 'PAN', 'GSTIN', 'UPI_ID', 'IFSC', 'PHONE_IN', 'VEHICLE_IN',
  'API_KEY', 'PASSWORD', 'EMAIL', 'IP_ADDRESS',
  'PERSON', 'ORG', 'LOCATION',
] as const
export type EntityType = (typeof ENTITY_TYPES)[number]

export const ACTIONS: Action[] = ['ALLOW', 'SANITIZE', 'PRIVATE_ROUTE', 'BLOCK']
export const SEVERITIES: Severity[] = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']

export interface Health {
  status: string
  ner: {
    backend: string // "muril+gazetteer" | "spacy+gazetteer"
    loaded: boolean
    model: string
    error: string | null
    muril: { folder: string; found: boolean; loaded: boolean; temperature: number | null; error: string | null }
  }
  gemini: { configured: boolean; active: boolean; model: string }
  ollama: { reachable: boolean; active: boolean; model: string; url: string }
  demo_mode: boolean
  policy: { valid: boolean; error: string | null }
  warmup_ms: number | null
}

export interface Span {
  start: number
  end: number
  type: string
  text: string
  confidence: number
  severity: Severity
  source: string
  treatment: Treatment
}

export interface ScanResult {
  original: string
  protected_text: string
  spans: Span[]
  risk_score: number
  risk_level: RiskLevel
  action: Action
  reasons: string[]
  latency_ms: number
}

export interface ChatMessage {
  role: 'system' | 'user' | 'assistant'
  content: string
}

export interface ChatResult extends ScanResult {
  sent_text: string | null
  route: Route
  model: string | null
  reply: string | null
  restored_reply: string | null
  fallback_reason?: string | null
  llm_latency_ms?: number | null
  system_note?: string | null
}

export interface AuditRow {
  id: number
  timestamp: string
  risk_score: number
  risk_level: string
  action: string
  entity_counts: Record<string, number>
  treatment_counts: Record<string, number>
  epsilon_used: number | null
  route: Route
  model: string | null
  prompt_length: number
  latency_ms: number
  source: 'scan' | 'chat'
  is_demo: boolean
}

export interface DayBucket {
  time: string // YYYY-MM-DD (UTC)
  count: number
  by_action: Partial<Record<Action, number>>
}

export interface Stats {
  total: number
  demo_rows: number
  by_action: Record<string, number>
  by_entity_type: Record<string, number>
  by_risk_level: Record<string, number>
  by_treatment: Record<string, number>
  avg_latency_ms: number
  over_time: DayBucket[]
}

export interface EntityPolicy {
  severity: Severity
  action: Action
  epsilon: number
  min_confidence?: number | null
}

export interface Policy {
  global: { tau_high: number; tau_low: number; demo_seed: number | null }
  entities: Record<string, EntityPolicy>
}

export interface ResultFile {
  file: string
  data: unknown
}
