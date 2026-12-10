import { useMemo } from 'react'
import { FlaskConical, RefreshCw } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { PageHeader } from '@/components/layout/PageHeader'
import { EmptyState } from '@/components/common/EmptyState'
import { Panel } from '@/components/common/Panel'
import { ResultSectionView } from '@/components/results/ResultSectionView'
import { useApi } from '@/hooks/useApi'
import { api } from '@/lib/api'
import { usePageTitle } from '@/hooks/usePageTitle'
import { normaliseResults } from '@/lib/results'

const EXAMPLE_FORMAT = `// eval/results/baselines.json
{ "kind": "baselines",
  "rows": [ { "system": "Regex only", "precision": 0.91, "recall": 0.62, "f1": 0.74 },
            { "system": "PromptGate", "precision": 0.94, "recall": 0.88, "f1": 0.91 } ] }

// eval/results/language.json
{ "kind": "language",
  "rows": [ { "system": "PromptGate", "english_f1": 0.92, "hinglish_f1": 0.87 } ] }

// eval/results/epsilon_sweep.json
{ "kind": "epsilon_sweep",
  "points": [ { "epsilon": 0.5, "utility": 0.61, "leakage": 0.08 },
              { "epsilon": 2.0, "utility": 0.83, "leakage": 0.21 } ] }`

export default function Results() {
  usePageTitle('Results')
  const res = useApi(api.results)
  const sections = useMemo(() => normaliseResults(res.data?.results ?? []), [res.data])
  const runInfo = useMemo(() => {
    const f = res.data?.results.find((r) => r.file === 'run_info.json')
    return (f?.data ?? null) as { status?: string; generated_at?: string; n_prompts?: number; mode?: string } | null
  }, [res.data])

  return (
    <>
      <PageHeader
        eyebrow="Results"
        title="Evaluation results"
        description="How PromptGate compares with baselines, how it holds up on Hinglish, and the privacy/utility trade-off across ε."
        actions={
          <Button variant="outline" size="sm" className="border-line" onClick={res.reload} disabled={res.loading}>
            <RefreshCw className={res.loading ? 'animate-spin' : undefined} /> Refresh
          </Button>
        }
      />

      {runInfo && (
        <p className="mb-4 inline-flex flex-wrap items-center gap-x-2 rounded-full border border-line bg-surface px-3 py-1 text-sm text-muted-foreground">
          {runInfo.status && <span className="font-medium text-warn">{runInfo.status}</span>}
          {runInfo.n_prompts != null && <span>{runInfo.n_prompts} test prompts</span>}
          {runInfo.generated_at && <span>· generated {runInfo.generated_at}</span>}
        </p>
      )}

      {res.loading && !res.data ? (
        <div className="space-y-6">
          <Skeleton className="h-80 rounded-xl" />
          <Skeleton className="h-64 rounded-xl" />
        </div>
      ) : !res.data && res.error ? (
        <Panel>
          <EmptyState
            icon={FlaskConical}
            title="Results unavailable"
            description="The API could not be reached. Start the backend and press Refresh."
          />
        </Panel>
      ) : sections.length === 0 ? (
        <Panel>
          <EmptyState
            icon={FlaskConical}
            title="No evaluation results yet"
            description={
              <>
                This page reads every JSON file in <code className="font-mono text-foreground">eval/results/</code>.
                Once the evaluation step has been run, its output files appear here as tables and charts.
                Press Refresh after new files are written.
              </>
            }
          >
            <pre className="overflow-x-auto rounded-lg border border-line bg-black/30 p-4 text-left font-mono text-xs leading-5 text-muted-foreground">
              {EXAMPLE_FORMAT}
            </pre>
            <p className="mt-3 text-xs text-muted-foreground">
              Expected file format (the numbers above are illustrative only, not measured results).
            </p>
          </EmptyState>
        </Panel>
      ) : (
        <div className="space-y-6">
          {sections.map((s, i) => <ResultSectionView key={`${s.file}-${i}`} section={s} />)}
        </div>
      )}
    </>
  )
}
