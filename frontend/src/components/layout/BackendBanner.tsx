import { AnimatePresence, motion } from 'framer-motion'
import { RefreshCw, ServerOff } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useHealth } from '@/hooks/useHealth'
import { CopyCommand } from '@/components/common/CopyCommand'

/** Shown when /health cannot be reached, with instructions to start the backend.
 *  It floats over the page (fixed) so the layout never shifts when it appears or disappears. */
export function BackendBanner() {
  const { state, refresh } = useHealth()

  return (
    <AnimatePresence initial={false}>
      {state === 'offline' && (
        <motion.div
          role="alert"
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: 12 }}
          transition={{ duration: 0.2 }}
          className="fixed inset-x-3 bottom-3 z-40 mx-auto max-w-3xl rounded-xl border border-warn/30 bg-popover/95 shadow-2xl backdrop-blur"
        >
          <div className="flex flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center">
            <div className="flex items-start gap-3">
              <ServerOff className="mt-0.5 size-5 shrink-0 text-warn" />
              <div className="text-sm">
                <p className="font-medium">The PromptGate API is not running.</p>
                <p className="text-muted-foreground">Start it from the repo root in PowerShell, then press Retry.</p>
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
