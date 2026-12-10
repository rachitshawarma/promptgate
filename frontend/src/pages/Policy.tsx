import { useMemo, useState } from 'react'
import { toast } from 'sonner'
import { FileCog, Loader2, RotateCcw, Save, Undo2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Slider } from '@/components/ui/slider'
import { PageHeader } from '@/components/layout/PageHeader'
import { EmptyState } from '@/components/common/EmptyState'
import { Panel } from '@/components/common/Panel'
import { EntityRow } from '@/components/policy/EntityRow'
import { TauBands } from '@/components/policy/TauBands'
import { useApi } from '@/hooks/useApi'
import { api, isOffline } from '@/lib/api'
import { defaultPolicy } from '@/lib/policyDefaults'
import { groupMeta, groupOf, type EntityGroup } from '@/lib/theme'
import { usePageTitle } from '@/hooks/usePageTitle'
import { ENTITY_TYPES, type Policy } from '@/lib/types'

function TauSlider({
  label, value, min, max, onChange,
}: {
  label: string
  value: number
  min: number
  max: number
  onChange: (v: number) => void
}) {
  const id = `tau-${label.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`
  return (
    <div>
      <div className="mb-2.5 flex items-center justify-between">
        <span id={id} className="text-sm">{label}</span>
        <span className="font-mono text-sm tabular-nums">{value.toFixed(2)}</span>
      </div>
      <Slider
        aria-labelledby={id}
        min={0}
        max={1}
        step={0.01}
        value={[value]}
        onValueChange={([v]) => onChange(Math.min(max, Math.max(min, Math.round(v * 100) / 100)))}
      />
    </div>
  )
}

export default function PolicyPage() {
  usePageTitle('Policy')
  const remote = useApi(api.policy)
  // `saved` = last policy known to be in policies.yaml; `draft` = the form (null = unchanged).
  const [savedOverride, setSaved] = useState<Policy | null>(null)
  const [draftState, setDraft] = useState<Policy | null>(null)
  const [saving, setSaving] = useState(false)
  const saved = savedOverride ?? remote.data
  const draft = draftState ?? saved

  const dirty = useMemo(() => canonical(saved) !== canonical(draft), [saved, draft])
  const isDefault = useMemo(
    () => !draft || canonical(withSeed(defaultPolicy(), draft.global.demo_seed)) === canonical(draft),
    [draft],
  )

  const save = async () => {
    if (!draft) return
    setSaving(true)
    try {
      const next = await api.savePolicy(draft)
      setSaved(next)
      setDraft(null)
      toast.success('Policy saved', { description: 'policies.yaml updated. New requests use it immediately.' })
    } catch (e) {
      toast.error(isOffline(e) ? 'Backend not reachable' : 'Policy rejected', {
        description: isOffline(e) ? 'Start the API and try again.' : e instanceof Error ? e.message : String(e),
      })
    } finally {
      setSaving(false)
    }
  }

  const resetDefaults = () => {
    if (!draft) return
    setDraft(withSeed(defaultPolicy(), draft.global.demo_seed))
    toast('Defaults loaded', { description: 'Review the form, then press Save to apply.' })
  }

  const groups = Object.keys(groupMeta) as EntityGroup[]

  return (
    <>
      <PageHeader
        eyebrow="Policy"
        title="Policy editor"
        description="Choose what happens to each entity type. The strictest action across a prompt wins: Block > Private route > Sanitize > Allow."
        actions={
          draft && (
            <>
              <Button variant="ghost" size="sm" onClick={resetDefaults} disabled={isDefault || saving}>
                <RotateCcw /> Reset to defaults
              </Button>
              <Button variant="outline" size="sm" className="border-line" onClick={() => setDraft(null)} disabled={!dirty || saving}>
                <Undo2 /> Discard
              </Button>
              <Button size="sm" onClick={() => void save()} disabled={!dirty || saving}>
                {saving ? <Loader2 className="animate-spin" /> : <Save />} Save
              </Button>
            </>
          )
        }
      />

      {!draft ? (
        remote.loading ? (
          <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
            <Skeleton className="h-[520px] rounded-xl" />
            <Skeleton className="h-72 rounded-xl" />
          </div>
        ) : (
          <Panel>
            <EmptyState
              icon={FileCog}
              title="Policy unavailable"
              description="The API could not be reached, so the current policy can't be loaded. Start the backend and retry."
            >
              <Button variant="outline" className="border-line" onClick={remote.reload}>Retry</Button>
            </EmptyState>
          </Panel>
        )
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-[1fr_340px]">
          <div className="space-y-6">
            {groups.map((g) => (
              <Panel
                key={g}
                title={
                  <span className="inline-flex items-center gap-2">
                    <span className="size-2 rounded-full" style={{ background: groupMeta[g].color }} />
                    {groupMeta[g].label}
                  </span>
                }
                bodyClassName="py-1"
              >
                <div className="hidden grid-cols-[180px_150px_170px_1fr] gap-x-4 border-b border-line pt-2 pb-2 text-xs text-muted-foreground md:grid">
                  <span>Entity</span><span>Severity</span><span>Action</span><span>LDP budget ε (lower = more noise)</span>
                </div>
                {ENTITY_TYPES.filter((t) => groupOf(t) === g && draft.entities[t]).map((t) => (
                  <EntityRow
                    key={t}
                    type={t}
                    value={draft.entities[t]}
                    onChange={(next) => setDraft({ ...draft, entities: { ...draft.entities, [t]: next } })}
                  />
                ))}
              </Panel>
            ))}
          </div>

          <div className="space-y-6 lg:sticky lg:top-20">
            <Panel title="Confidence gate" description="How each Sanitize span is protected">
              <div className="space-y-5">
                <TauSlider
                  label="τ high · redact at or above"
                  value={draft.global.tau_high}
                  min={draft.global.tau_low + 0.01}
                  max={1}
                  onChange={(v) => setDraft({ ...draft, global: { ...draft.global, tau_high: v } })}
                />
                <TauSlider
                  label="τ low · perturb at or above"
                  value={draft.global.tau_low}
                  min={0}
                  max={draft.global.tau_high - 0.01}
                  onChange={(v) => setDraft({ ...draft, global: { ...draft.global, tau_low: v } })}
                />
                <TauBands tauLow={draft.global.tau_low} tauHigh={draft.global.tau_high} />
              </div>
            </Panel>
            <div className="rounded-xl border border-line px-4 py-3 text-xs text-muted-foreground">
              {dirty ? (
                <span className="inline-flex items-center gap-2 text-warn">
                  <span className="size-1.5 rounded-full bg-warn" /> Unsaved changes
                </span>
              ) : (
                <span className="inline-flex items-center gap-2">
                  <span className="size-1.5 rounded-full bg-ok" /> In sync with policies.yaml
                </span>
              )}
              <p className="mt-1.5">
                Demo seed: <span className="font-mono">{draft.global.demo_seed ?? 'none (true randomness)'}</span>
              </p>
            </div>
          </div>
        </div>
      )}
    </>
  )
}

/** Order-independent string form, so "dirty" ignores key order and null vs. missing. */
function canonical(p: Policy | null): string {
  if (!p) return ''
  return JSON.stringify({
    g: [p.global.tau_high, p.global.tau_low, p.global.demo_seed ?? null],
    e: Object.keys(p.entities).sort().map((t) => {
      const e = p.entities[t]
      return [t, e.severity, e.action, e.epsilon, e.min_confidence ?? null]
    }),
  })
}

function withSeed(p: Policy, seed: number | null): Policy {
  return { ...p, global: { ...p.global, demo_seed: seed } }
}
