import { LogoMark } from './Logo'

export function Footer() {
  return (
    <footer className="mt-auto border-t border-line">
      <div className="mx-auto flex max-w-6xl flex-col gap-2 px-4 py-6 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <span className="inline-flex items-center gap-2">
          <LogoMark className="size-4 text-brand" />
          PromptGate · privacy middleware for LLM prompts
        </span>
        <span>Runs locally · logs metadata only · no prompt text stored</span>
      </div>
    </footer>
  )
}
