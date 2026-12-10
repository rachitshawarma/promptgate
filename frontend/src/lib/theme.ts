import type { Action, Treatment } from './types'

/**
 * Typed bridge to the CSS tokens in index.css. Use these for inline styles and charts.
 * Hex values are duplicated here because Recharts needs real colours, not CSS vars.
 */
export const colors = {
  bg: '#0a0b0d',
  surface: '#101215',
  line: 'rgba(255,255,255,0.08)',
  grid: 'rgba(255,255,255,0.06)',
  text: '#ececef',
  textSoft: '#cfd2d8',
  muted: '#9ea4ae',
  dim: 'rgba(255,255,255,0.45)',
  faint: 'rgba(255,255,255,0.28)',
  track: 'rgba(255,255,255,0.06)',
  chip: 'rgba(255,255,255,0.08)',
  popover: '#14171b',
  ldpText: '#ddd3ff',
  brand: '#2dd4bf',
  ldp: '#a78bfa',
} as const

export type EntityGroup = 'id' | 'secret' | 'name'

export const groupMeta: Record<EntityGroup, { label: string; color: string }> = {
  id: { label: 'Indian IDs', color: '#f5b544' },
  secret: { label: 'Secrets & contact', color: '#f2667a' },
  name: { label: 'Names, orgs & places', color: '#6cb6ff' },
}

const GROUP_OF: Record<string, EntityGroup> = {
  AADHAAR: 'id', PAN: 'id', GSTIN: 'id', UPI_ID: 'id', IFSC: 'id', PHONE_IN: 'id', VEHICLE_IN: 'id',
  API_KEY: 'secret', PASSWORD: 'secret', EMAIL: 'secret', IP_ADDRESS: 'secret',
  PERSON: 'name', ORG: 'name', LOCATION: 'name',
}

export function groupOf(type: string): EntityGroup {
  return GROUP_OF[type] ?? 'name'
}

export function entityColor(type: string): string {
  return groupMeta[groupOf(type)].color
}

export const entityLabel: Record<string, string> = {
  AADHAAR: 'Aadhaar', PAN: 'PAN', GSTIN: 'GSTIN', UPI_ID: 'UPI ID', IFSC: 'IFSC',
  PHONE_IN: 'Phone', VEHICLE_IN: 'Vehicle no.', API_KEY: 'API key', PASSWORD: 'Password',
  EMAIL: 'Email', IP_ADDRESS: 'IP address', PERSON: 'Person', ORG: 'Organisation',
  LOCATION: 'Location',
}

export const actionMeta: Record<Action, { label: string; short: string; color: string; blurb: string }> = {
  ALLOW: { label: 'Allow', short: 'Allowed', color: '#a3adbb', blurb: 'Sent to the cloud model unchanged.' },
  SANITIZE: { label: 'Sanitize', short: 'Sanitised', color: '#2dd4bf', blurb: 'Sensitive spans protected, then sent to the cloud.' },
  PRIVATE_ROUTE: { label: 'Private route', short: 'Private route', color: '#8b93ff', blurb: 'Kept on this machine and answered by a local model.' },
  BLOCK: { label: 'Block', short: 'Blocked', color: '#f0524f', blurb: 'Nothing was sent. The prompt never left this machine.' },
}

export function actionOf(a: string): Action {
  return (a in actionMeta ? a : 'ALLOW') as Action
}

export const levelColor: Record<string, string> = {
  LOW: '#3fcf8e',
  MEDIUM: '#f5b544',
  HIGH: '#f98a4b',
  CRITICAL: '#f0524f',
}

export const treatmentMeta: Record<Treatment, { label: string; hint: string }> = {
  redacted: { label: 'Redacted', hint: 'Replaced with a typed placeholder, restored in the reply' },
  perturbed: { label: 'Perturbed (LDP)', hint: 'Characters randomised with local differential privacy' },
  kept: { label: 'Kept', hint: 'Below the confidence gate, or the whole prompt was routed/blocked' },
}

export const routeLabel: Record<string, string> = {
  gemini: 'Gemini · cloud',
  ollama: 'Ollama · local',
  mock: 'Mock reply',
  none: 'Not sent',
}

/** `#rrggbb` + alpha (0..1) → rgba() string. */
export function alpha(hex: string, a: number): string {
  const n = parseInt(hex.slice(1), 16)
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`
}

export const ease = [0.22, 1, 0.36, 1] as const
