import { AnimatePresence, motion } from 'framer-motion'
import { RefreshCw, ServerOff } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useHealth } from '@/hooks/useHealth'
import { CopyCommand } from '@/components/common/CopyCommand'

/** Shown when /health cannot be reached, with instructions to start the backend. */
export function BackendBanner() {
  const { state, refresh } = useHealth()

  return (
    <AnimatePresence initial={false}>
      {state === 'offline' && (
        <motion.div
          role="alert"
          initial={{ height: 0, opacity: 0 }}
          animate={{ height: 'auto', opacity: 1 }}
          exit={{ height: 0, opacity: 0 }}
          transition={{ duration: 0.2 }}
          className="overflow-hidden border-b border-warn/20 bg-warn/[0.06]"
        >
          <div className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:px-6">
            <div className="flex items-start gap-3">
              <ServerOff className="mt-0.5 size-4 shrink-0 text-warn" />
              <div className="text-sm">
                <p className="font-medium">The PromptGate API is not running.</p>
                <p className="text-muted-foreground">
                  Start it from the repo root in PowerShell, then press Retry.
                </p>
              </div>
            </div>
            <div className="flex min-w-0 items-center gap-2 sm:ml-auto">
              <CopyCommand command="powershell -ExecutionPolicy Bypass -File scripts\start.ps1" />
              <Button size="sm" variant="outline" onClick={refresh}>
                <RefreshCw /> Retry
              </Button>
            </div>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
