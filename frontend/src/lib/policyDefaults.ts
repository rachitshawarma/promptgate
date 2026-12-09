import type { Policy, Severity, Action } from './types'
import { ENTITY_TYPES } from './types'

const SEVERITY: Record<string, Severity> = {
  AADHAAR: 'CRITICAL', API_KEY: 'CRITICAL',
  PASSWORD: 'HIGH', PAN: 'HIGH',
  GSTIN: 'MEDIUM', UPI_ID: 'MEDIUM', PHONE_IN: 'MEDIUM', EMAIL: 'MEDIUM', IP_ADDRESS: 'MEDIUM', PERSON: 'MEDIUM',
  ORG: 'LOW', IFSC: 'LOW', VEHICLE_IN: 'LOW', LOCATION: 'LOW',
}

const ACTION: Record<string, Action> = {
  AADHAAR: 'BLOCK', API_KEY: 'BLOCK', PASSWORD: 'PRIVATE_ROUTE', LOCATION: 'ALLOW',
}

/** The project defaults from CLAUDE.md (same as the shipped policies.yaml). */
export function defaultPolicy(): Policy {
  const entities: Policy['entities'] = {}
  for (const t of ENTITY_TYPES) {
    entities[t] = {
      severity: SEVERITY[t],
      action: ACTION[t] ?? 'SANITIZE',
      epsilon: 1.0,
      ...(t === 'AADHAAR' ? { min_confidence: 0.85 } : {}),
    }
  }
  return { global: { tau_high: 0.85, tau_low: 0.4, demo_seed: null }, entities }
}
