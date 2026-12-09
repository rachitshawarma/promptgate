import { Ban, Check, HardDrive, ShieldCheck, type LucideIcon } from 'lucide-react'
import { actionMeta, actionOf, alpha } from '@/lib/theme'
import type { Action } from '@/lib/types'
import { cn } from '@/lib/utils'

const ACTION_ICON: Record<Action, LucideIcon> = {
  ALLOW: Check,
  SANITIZE: ShieldCheck,
  PRIVATE_ROUTE: HardDrive,
  BLOCK: Ban,
}

/** Coloured pill for a policy action. `lg` is the big result badge on the Playground. */
export function ActionBadge({
  action, size = 'sm', label, className,
}: {
  action: string
  size?: 'sm' | 'lg'
  label?: string
  className?: string
}) {
  const a = actionOf(action)
  const meta = actionMeta[a]
  const Icon = ACTION_ICON[a]
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border font-medium whitespace-nowrap',
        size === 'lg' ? 'h-10 px-4 font-mono text-sm tracking-wide' : 'h-6 px-2.5 text-[11px]',
        className,
      )}
      style={{ color: meta.color, borderColor: alpha(meta.color, 0.35), background: alpha(meta.color, 0.1) }}
    >
      <Icon className={size === 'lg' ? 'size-4' : 'size-3'} />
      {label ?? (size === 'lg' ? a : meta.short)}
    </span>
  )
}
