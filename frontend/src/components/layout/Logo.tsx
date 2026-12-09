import { cn } from '@/lib/utils'

/** Gate mark: a shield outline with a horizontal "gate" bar. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true" className={cn('size-6', className)}>
      <path
        d="M12 2.75 4.75 5.5v5.6c0 4.6 3.05 8.55 7.25 10.15 4.2-1.6 7.25-5.55 7.25-10.15V5.5L12 2.75Z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <path d="M8 11.5h8" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      <path d="M12 8v7" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" opacity=".45" />
    </svg>
  )
}

export function Logo() {
  return (
    <span className="flex items-center gap-2">
      <span className="grid size-8 place-items-center rounded-lg border border-brand/30 bg-brand/10 text-brand">
        <LogoMark className="size-5" />
      </span>
      <span className="text-[15px] font-semibold tracking-tight">PromptGate</span>
    </span>
  )
}
