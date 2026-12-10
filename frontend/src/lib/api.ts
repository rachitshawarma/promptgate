import type {
  AuditRow, ChatMessage, ChatResult, Health, Policy, ResultFile, ScanResult, Stats,
} from './types'

/**
 * Single typed API client. Base URL comes from VITE_API_URL; by default it is port 8000 on the
 * same host that served the page, so the UI also works when opened from a phone on the LAN.
 */
function defaultBase(): string {
  const host = typeof window !== 'undefined' ? window.location.hostname : ''
  return host && host !== 'localhost' ? `http://${host}:8000` : 'http://127.0.0.1:8000'
}

export const API_BASE: string = (
  (import.meta.env.VITE_API_URL as string | undefined) || defaultBase()
).replace(/\/$/, '')

export class ApiError extends Error {
  readonly status: number
  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/** True when the backend could not be reached at all (vs. an HTTP error or a timeout). */
export function isOffline(err: unknown): boolean {
  return err instanceof ApiError && err.status === 0
}

/** Status used for a request that took longer than its timeout. */
export const TIMEOUT_STATUS = 408

function detailMessage(body: unknown, status: number): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      return detail
        .map((d) => {
          const item = d as { loc?: unknown[]; msg?: string }
          const loc = Array.isArray(item.loc) ? item.loc.slice(1).join('.') : ''
          return loc ? `${loc}: ${item.msg ?? ''}` : (item.msg ?? '')
        })
        .join('; ')
    }
  }
  return `Request failed (HTTP ${status})`
}

async function request<T>(path: string, init?: RequestInit, timeoutMs = 30_000): Promise<T> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
      signal: controller.signal,
    })
  } catch {
    if (controller.signal.aborted) {
      throw new ApiError(`Request timed out after ${Math.round(timeoutMs / 1000)} s`, TIMEOUT_STATUS)
    }
    throw new ApiError('Backend not reachable', 0)
  } finally {
    clearTimeout(timer)
  }
  let body: unknown = null
  try {
    body = await res.json()
  } catch {
    body = null
  }
  if (!res.ok) throw new ApiError(detailMessage(body, res.status), res.status)
  return body as T
}

export const api = {
  health: () => request<Health>('/health', undefined, 5_000),
  scan: (text: string) =>
    request<ScanResult>('/v1/scan', { method: 'POST', body: JSON.stringify({ text }) }),
  chat: (messages: ChatMessage[]) =>
    request<ChatResult>(
      '/v1/chat', { method: 'POST', body: JSON.stringify({ messages }) }, 75_000,
    ),
  audit: (limit = 100) => request<AuditRow[]>(`/v1/audit?limit=${limit}`),
  stats: () => request<Stats>('/v1/stats'),
  clearDemo: () => request<{ deleted: number }>('/v1/audit/demo', { method: 'DELETE' }),
  policy: () => request<Policy>('/v1/policy'),
  savePolicy: (policy: Policy) =>
    request<Policy>('/v1/policy', { method: 'PUT', body: JSON.stringify(policy) }),
  results: () => request<{ results: ResultFile[] }>('/v1/results'),
}
