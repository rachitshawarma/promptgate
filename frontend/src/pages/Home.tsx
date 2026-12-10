import { motion } from 'framer-motion'
import { Link } from 'react-router'
import { ArrowRight, Gauge, MessageSquare, Radar, Scale, ShieldCheck, type LucideIcon } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { HeroDemo } from '@/components/home/HeroDemo'
import { entityColor, ease, groupMeta, groupOf, alpha } from '@/lib/theme'
import { usePageTitle } from '@/hooks/usePageTitle'
import { ENTITY_TYPES } from '@/lib/types'

const STEPS: { icon: LucideIcon; title: string; body: string }[] = [
  { icon: Radar, title: 'Detect', body: '14 entity types: Indian IDs with checksum validation, secrets, and names, including in Hinglish.' },
  { icon: Gauge, title: 'Score', body: 'Every span carries a confidence. Risk combines severity × confidence across the whole prompt.' },
  { icon: Scale, title: 'Decide', body: 'A YAML policy picks Allow, Sanitize, Private route or Block. The strictest action wins.' },
  { icon: ShieldCheck, title: 'Protect', body: 'Typed redaction for sure hits, character-level LDP for uncertain ones, restored in the reply.' },
]

const fade = (delay: number) => ({
  initial: { opacity: 0, y: 10 },
  animate: { opacity: 1, y: 0 },
  transition: { delay, duration: 0.4, ease },
})

export default function Home() {
  usePageTitle()
  return (
    <div className="space-y-20 sm:space-y-28">
      <section className="relative isolate pt-4 text-center sm:pt-10">
        <div aria-hidden="true" className="pg-hero-glow pointer-events-none absolute top-[-120px] left-1/2 -z-10 h-[420px] w-[720px] max-w-full -translate-x-1/2" />
        <motion.p {...fade(0)} className="mx-auto mb-5 inline-flex items-center gap-2 rounded-full border border-line bg-surface/70 px-3 py-1 text-xs text-muted-foreground">
          <span className="size-1.5 rounded-full bg-brand" />
          Privacy middleware for cloud LLMs · built for India
        </motion.p>
        <motion.h1 {...fade(0.05)} className="mx-auto max-w-3xl text-4xl font-semibold tracking-tight text-balance sm:text-6xl">
          Your prompts, safe before they leave.
        </motion.h1>
        <motion.p {...fade(0.1)} className="mx-auto mt-5 max-w-xl text-[15px] text-pretty text-muted-foreground sm:text-lg">
          PromptGate scans every prompt on your machine, finds Aadhaar, PAN, UPI, secrets and names, and
          redacts, perturbs, reroutes or blocks them before anything reaches a cloud model.
        </motion.p>
        <motion.div {...fade(0.15)} className="mt-8 flex flex-wrap justify-center gap-3">
          <Button asChild size="lg" className="h-10 px-5">
            <Link to="/playground">
              Open Playground <ArrowRight />
            </Link>
          </Button>
          <Button asChild size="lg" variant="outline" className="h-10 border-line bg-surface/60 px-5">
            <Link to="/chat">
              <MessageSquare /> Try protected chat
            </Link>
          </Button>
        </motion.div>
        <motion.div {...fade(0.25)} className="mx-auto mt-14 max-w-4xl text-left">
          <HeroDemo />
        </motion.div>
      </section>

      <section aria-labelledby="how">
        <div className="mb-8 text-center">
          <p className="mb-2 font-mono text-xs tracking-[0.18em] text-brand uppercase">How it works</p>
          <h2 id="how" className="text-2xl font-semibold tracking-tight sm:text-3xl">Four steps, all on your machine</h2>
        </div>
        <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((s, i) => (
            <motion.li
              key={s.title}
              initial={{ opacity: 0, y: 12 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: '-60px' }}
              transition={{ delay: i * 0.08, duration: 0.35, ease }}
              className="pg-card relative p-5"
            >
              <div className="flex items-center justify-between">
                <span className="grid size-9 place-items-center rounded-lg border border-brand/25 bg-brand/10 text-brand">
                  <s.icon className="size-4" />
                </span>
                <span className="font-mono text-xs text-muted-foreground">0{i + 1}</span>
              </div>
              <h3 className="mt-4 font-medium">{s.title}</h3>
              <p className="mt-1.5 text-sm text-muted-foreground">{s.body}</p>
              {i < STEPS.length - 1 && (
                <ArrowRight aria-hidden="true" className="absolute top-1/2 -right-[11px] z-10 hidden size-4 -translate-y-1/2 text-muted-foreground/50 lg:block" />
              )}
            </motion.li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="coverage" className="pg-card p-6 sm:p-8">
        <div className="grid gap-8 lg:grid-cols-[1fr_1.4fr] lg:items-center">
          <div>
            <h2 id="coverage" className="text-xl font-semibold tracking-tight">What it looks for</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              Rules with real validation (Verhoeff for Aadhaar, the official GSTIN check character, PAN holder
              types) plus NER and an Indian name gazetteer. One colour per group, everywhere in the product.
            </p>
          </div>
          <div className="space-y-3">
            {(Object.keys(groupMeta) as (keyof typeof groupMeta)[]).map((g) => (
              <div key={g} className="flex flex-wrap items-center gap-2">
                <span className="w-full shrink-0 text-sm text-muted-foreground sm:w-44">{groupMeta[g].label}</span>
                {ENTITY_TYPES.filter((t) => groupOf(t) === g).map((t) => (
                  <span
                    key={t}
                    className="rounded-md border px-2 py-0.5 font-mono text-sm"
                    style={{ color: entityColor(t), borderColor: alpha(entityColor(t), 0.25), background: alpha(entityColor(t), 0.08) }}
                  >
                    {t}
                  </span>
                ))}
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="flex flex-col items-center gap-4 pb-4 text-center">
        <h2 className="text-2xl font-semibold tracking-tight">See it on your own text</h2>
        <p className="max-w-md text-sm text-muted-foreground">
          Paste anything into the Playground: nothing is stored, and only metadata reaches the audit log.
        </p>
        <div className="flex flex-wrap justify-center gap-3">
          <Button asChild>
            <Link to="/playground">Open Playground <ArrowRight /></Link>
          </Button>
          <Button asChild variant="outline" className="border-line bg-surface/60">
            <Link to="/chat">Open Chat</Link>
          </Button>
        </div>
      </section>
    </div>
  )
}
