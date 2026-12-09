import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useState } from 'react'
import { ArrowRight, ScanLine } from 'lucide-react'
import { ActionBadge } from '@/components/scan/ActionBadge'
import { PlaceholderChip } from '@/components/scan/PlaceholderChip'
import { useReducedMotion } from '@/hooks/useReducedMotion'
import { alpha, entityColor, levelColor } from '@/lib/theme'

// Fake, checksum-valid values (generated). They belong to nobody.
const TEXT = 'Bhai mera Aadhaar 7260 1815 9082 aur PAN ABCPS1234K hai, Rohan Sharma ke naam pe. Loan form bhar do please.'
const ENTITIES = [
  { value: '7260 1815 9082', type: 'AADHAAR', placeholder: '[AADHAAR_1]', conf: 97 },
  { value: 'ABCPS1234K', type: 'PAN', placeholder: '[PAN_1]', conf: 97 },
  { value: 'Rohan Sharma', type: 'PERSON', placeholder: '[PERSON_1]', conf: 90 },
]

type Phase = 'typing' | 'scanning' | 'protecting' | 'done'

interface Piece {
  text: string
  start: number
  entity?: (typeof ENTITIES)[number]
  index?: number
}

function pieces(): Piece[] {
  const out: Piece[] = []
  let cursor = 0
  ENTITIES.forEach((e, index) => {
    const at = TEXT.indexOf(e.value, cursor)
    out.push({ text: TEXT.slice(cursor, at), start: cursor })
    out.push({ text: e.value, start: at, entity: e, index })
    cursor = at + e.value.length
  })
  out.push({ text: TEXT.slice(cursor), start: cursor })
  return out
}

const PARTS = pieces()

/** Auto-playing, client-side demo: type → detect → protect → decide, then loop. */
export function HeroDemo() {
  const reduced = useReducedMotion()
  const [typed, setTyped] = useState(reduced ? TEXT.length : 0)
  const [phase, setPhase] = useState<Phase>(reduced ? 'done' : 'typing')
  const [found, setFound] = useState(reduced ? ENTITIES.length : 0)
  const [cycle, setCycle] = useState(0)

  useEffect(() => {
    if (reduced) return
    const timers: ReturnType<typeof setTimeout>[] = []
    const at = (ms: number, fn: () => void) => timers.push(setTimeout(fn, ms))
    const typeMs = 22
    for (let i = 1; i <= TEXT.length; i++) at(i * typeMs, () => setTyped(i))
    const t0 = TEXT.length * typeMs + 350
    at(t0, () => setPhase('scanning'))
    ENTITIES.forEach((_, i) => at(t0 + 250 + i * 320, () => setFound(i + 1)))
    const t1 = t0 + 250 + ENTITIES.length * 320 + 600
    at(t1, () => setPhase('protecting'))
    at(t1 + 700, () => setPhase('done'))
    at(t1 + 5200, () => {
      setTyped(0)
      setFound(0)
      setPhase('typing')
      setCycle((c) => c + 1)
    })
    return () => timers.forEach(clearTimeout)
  }, [cycle, reduced])

  const protectedView = phase === 'protecting' || phase === 'done'

  return (
    <div className="pg-card overflow-hidden shadow-2xl shadow-black/50">
      <div className="flex items-center gap-2 border-b border-line px-4 py-2.5">
        <span className="flex gap-1.5" aria-hidden="true">
          <span className="size-2.5 rounded-full bg-white/10" />
          <span className="size-2.5 rounded-full bg-white/10" />
          <span className="size-2.5 rounded-full bg-white/10" />
        </span>
        <span className="ml-2 font-mono text-[11px] text-muted-foreground">prompt → promptgate → cloud</span>
        <span className="ml-auto inline-flex items-center gap-1.5 font-mono text-[11px] text-muted-foreground">
          <ScanLine className={phase === 'scanning' ? 'size-3.5 animate-pulse text-brand' : 'size-3.5'} />
          {phase === 'typing' ? 'waiting' : phase === 'scanning' ? 'scanning' : 'protected'}
        </span>
      </div>

      <div className="grid gap-0 md:grid-cols-[1fr_auto]">
        <div className="min-h-[148px] p-5 font-mono text-[13px] leading-7 sm:p-6 sm:text-sm sm:leading-8" aria-live="off">
          <span className="sr-only">
            Example: a Hinglish prompt containing an Aadhaar number, a PAN and a name is scanned and the three
            values are replaced with typed placeholders.
          </span>
          <span aria-hidden="true">
            {PARTS.map((p, i) => {
              const visible = p.text.slice(0, Math.max(0, typed - p.start))
              if (!p.entity) return <span key={i}>{visible}</span>
              const color = entityColor(p.entity.type)
              const hit = (p.index ?? 0) < found
              if (protectedView) {
                return (
                  <motion.span key={`${i}-p-${cycle}`} initial={{ opacity: 0, filter: 'blur(4px)' }} animate={{ opacity: 1, filter: 'blur(0px)' }} transition={{ delay: (p.index ?? 0) * 0.08, duration: 0.25 }}>
                    <PlaceholderChip text={p.entity.placeholder} />
                  </motion.span>
                )
              }
              return (
                <motion.span
                  key={`${i}-${cycle}`}
                  className="rounded-[3px] px-0.5"
                  animate={{
                    backgroundColor: alpha(color, hit ? 0.18 : 0),
                    boxShadow: hit ? `inset 0 -2px 0 ${color}` : 'inset 0 -2px 0 rgba(0,0,0,0)',
                  }}
                  transition={{ duration: 0.25 }}
                >
                  {visible}
                </motion.span>
              )
            })}
            {phase === 'typing' && <span className="ml-px inline-block h-4 w-[2px] translate-y-0.5 animate-pulse bg-brand" />}
          </span>
        </div>

        <div className="flex flex-row flex-wrap items-center gap-2 border-t border-line p-4 md:w-56 md:flex-col md:items-stretch md:border-t-0 md:border-l">
          {ENTITIES.map((e, i) => (
            <motion.div
              key={`${e.type}-${cycle}`}
              initial={false}
              animate={{ opacity: i < found ? 1 : 0.25 }}
              className="flex items-center gap-2 rounded-md border border-line bg-black/20 px-2.5 py-1.5 font-mono text-[11px]"
            >
              <span className="size-1.5 rounded-full" style={{ background: entityColor(e.type) }} />
              <span style={{ color: entityColor(e.type) }}>{e.type}</span>
              <span className="ml-auto text-muted-foreground tabular-nums">{e.conf}%</span>
            </motion.div>
          ))}
          <AnimatePresence>
            {phase === 'done' && (
              <motion.div
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                className="flex w-full flex-wrap items-center gap-2 md:mt-2 md:flex-col md:items-stretch"
              >
                <span className="flex items-center justify-between font-mono text-[11px] text-muted-foreground">
                  risk
                  <span className="ml-2" style={{ color: levelColor.CRITICAL }}>1.00 CRITICAL</span>
                </span>
                <span className="flex items-center gap-2 font-mono text-[11px] text-muted-foreground">
                  <ArrowRight className="size-3" /> <ActionBadge action="SANITIZE" />
                </span>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
      <p className="border-t border-line px-5 py-2 font-mono text-[10.5px] text-muted-foreground/80">
        Illustration with Aadhaar set to Sanitize. The default policy blocks a confirmed Aadhaar outright.
      </p>
    </div>
  )
}
