import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { ShieldCheck } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { getHealth, type Health } from '@/lib/api'

function StatusRow({ label, ok, detail }: { label: string; ok: boolean; detail: string }) {
  return (
    <div className="flex items-center justify-between py-1.5">
      <span className="text-sm">{label}</span>
      <span className="flex items-center gap-2">
        <span className="text-xs text-muted-foreground">{detail}</span>
        <Badge variant={ok ? 'default' : 'secondary'}>{ok ? 'OK' : 'off'}</Badge>
      </span>
    </div>
  )
}

export default function App() {
  const [health, setHealth] = useState<Health | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = () => {
    setError(null)
    getHealth()
      .then(setHealth)
      .catch((e: unknown) => {
        setHealth(null)
        setError(e instanceof Error ? e.message : String(e))
      })
  }

  useEffect(load, [])

  return (
    <main className="min-h-screen bg-background px-4 py-16 text-foreground">
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4 }}
        className="mx-auto max-w-xl space-y-6"
      >
        <header className="flex items-center gap-3">
          <ShieldCheck className="size-8" />
          <div>
            <h1 className="text-2xl font-semibold">PromptGate</h1>
            <p className="text-sm text-muted-foreground">
              Privacy middleware between you and cloud LLMs
            </p>
          </div>
        </header>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Backend status</CardTitle>
            <Button size="sm" variant="outline" onClick={load}>
              Refresh
            </Button>
          </CardHeader>
          <CardContent>
            {error && (
              <p className="text-sm text-destructive">
                Backend not reachable ({error}). Is it running on port 8000?
              </p>
            )}
            {!error && !health && <p className="text-sm text-muted-foreground">Checking…</p>}
            {health && (
              <div className="divide-y divide-border">
                <StatusRow label="NER model" ok={health.ner.loaded} detail={health.ner.model} />
                <StatusRow
                  label="Gemini"
                  ok={health.gemini.configured}
                  detail={health.gemini.configured ? 'key set' : 'no key → mock'}
                />
                <StatusRow
                  label="Ollama"
                  ok={health.ollama.reachable}
                  detail={health.ollama.model}
                />
                <StatusRow
                  label="Demo mode"
                  ok={!health.demo_mode}
                  detail={health.demo_mode ? 'forced mock' : 'off'}
                />
              </div>
            )}
          </CardContent>
        </Card>
      </motion.div>
    </main>
  )
}
