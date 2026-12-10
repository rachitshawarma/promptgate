import { Cloud, FlaskConical, HardDrive, type LucideIcon } from 'lucide-react'
import { actionMeta, alpha, colors } from '@/lib/theme'
import type { ChatResult } from '@/lib/types'

// tests/e2e_check.py looks for these labels to confirm the fallback is visible on screen.
export const PRIVATE_FALLBACK_LABEL = 'Private route · local fallback'
export const CLOUD_FALLBACK_LABEL = 'Mock reply · cloud fallback'

const WARN = '#f5b544'

interface BadgeInfo {
  icon: LucideIcon
  label: string
  color: string
  note: string | null
}

function describeRoute(r: ChatResult, localModelMissing: boolean): BadgeInfo {
  const isPrivate = r.action === 'PRIVATE_ROUTE'
  if (r.route === 'gemini') {
    return { icon: Cloud, label: `Gemini · cloud · ${r.model ?? ''}`.trim(), color: actionMeta.SANITIZE.color, note: null }
  }
  if (r.route === 'ollama') {
    return { icon: HardDrive, label: `Ollama · local · ${r.model ?? ''}`.trim(), color: actionMeta.PRIVATE_ROUTE.color, note: null }
  }
  const demo = (r.fallback_reason ?? '').startsWith('demo mode')
  if (isPrivate) {
    return {
      icon: HardDrive,
      label: PRIVATE_FALLBACK_LABEL,
      color: actionMeta.PRIVATE_ROUTE.color,
      note: demo
        ? 'Demo mode: the local model is not called. Nothing left this machine.'
        : localModelMissing
          ? 'Local model (Ollama) is not running, so a safe built-in reply was used. Nothing left this machine.'
          : `Local model did not answer (${r.fallback_reason ?? 'unknown error'}). Nothing left this machine.`,
    }
  }
  return {
    icon: FlaskConical,
    label: CLOUD_FALLBACK_LABEL,
    color: WARN,
    note: demo
      ? 'Demo mode: no cloud call is made; this is a built-in reply.'
      : r.fallback_reason === 'GEMINI_API_KEY not set'
        ? 'No Gemini key is configured, so a built-in reply was used.'
        : `Gemini did not answer, so a built-in reply was used. ${r.fallback_reason ?? ''}`.trim(),
  }
}

/** Which model really answered. Always visible (no hover needed), readable on a projector. */
export function RouteBadge({ r, localModelMissing }: { r: ChatResult; localModelMissing: boolean }) {
  const info = describeRoute(r, localModelMissing)
  const Icon = info.icon
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
      <span
        data-testid="route-badge"
        data-route={r.route}
        className="inline-flex h-7 items-center gap-1.5 rounded-full border px-3 font-mono text-xs font-medium"
        style={{ color: info.color, borderColor: alpha(info.color, 0.4), background: alpha(info.color, 0.1) }}
      >
        <Icon className="size-3.5 shrink-0" />
        {info.label}
      </span>
      {info.note && <span className="text-sm" style={{ color: colors.muted }}>{info.note}</span>}
    </div>
  )
}
