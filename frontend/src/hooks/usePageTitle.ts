import { useEffect } from 'react'

/** Sets the browser tab title, e.g. "Playground · PromptGate". */
export function usePageTitle(title?: string): void {
  useEffect(() => {
    document.title = title ? `${title} · PromptGate` : 'PromptGate · privacy gateway for LLM prompts'
  }, [title])
}
