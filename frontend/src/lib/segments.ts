import type { Span } from './types'

export interface OriginalSegment {
  text: string
  span?: Span
  /** Order of the span among highlighted spans (for staggered animation). */
  order?: number
}

export type ProtectedSegment =
  | { kind: 'text'; text: string }
  | { kind: 'placeholder'; text: string; span: Span }
  | { kind: 'perturbed'; span: Span; chars: { c: string; changed: boolean }[] }
  | { kind: 'kept'; text: string; span: Span }

const PLACEHOLDER = /^\[[A-Z_]+_\d+\]/

/** Sorted, non-overlapping spans (earliest start wins; longer span wins on ties). */
export function cleanSpans(spans: Span[]): Span[] {
  const sorted = [...spans].sort((a, b) => a.start - b.start || b.end - a.end)
  const out: Span[] = []
  let cursor = 0
  for (const s of sorted) {
    if (s.start < cursor || s.end <= s.start) continue
    out.push(s)
    cursor = s.end
  }
  return out
}

export function originalSegments(text: string, spans: Span[]): OriginalSegment[] {
  const out: OriginalSegment[] = []
  let cursor = 0
  cleanSpans(spans).forEach((s, order) => {
    if (s.end > text.length) return
    if (s.start > cursor) out.push({ text: text.slice(cursor, s.start) })
    out.push({ text: text.slice(s.start, s.end), span: s, order })
    cursor = s.end
  })
  if (cursor < text.length) out.push({ text: text.slice(cursor) })
  return out
}

/**
 * Align the protected text with the original using the spans.
 * Text between spans is identical in both; redacted spans become a placeholder,
 * perturbed spans keep their length (character-level LDP), kept spans are unchanged.
 * Returns null if the texts cannot be aligned (caller falls back to plain text).
 */
export function protectedSegments(
  original: string, protectedText: string, spans: Span[],
): ProtectedSegment[] | null {
  const out: ProtectedSegment[] = []
  let o = 0
  let p = 0
  for (const s of cleanSpans(spans)) {
    const gap = original.slice(o, s.start)
    if (protectedText.slice(p, p + gap.length) !== gap) return null
    if (gap) out.push({ kind: 'text', text: gap })
    p += gap.length
    const orig = original.slice(s.start, s.end)

    if (s.treatment === 'redacted') {
      const m = PLACEHOLDER.exec(protectedText.slice(p))
      if (!m) return null
      out.push({ kind: 'placeholder', text: m[0], span: s })
      p += m[0].length
    } else if (s.treatment === 'perturbed') {
      const noisy = protectedText.slice(p, p + orig.length)
      if (noisy.length !== orig.length) return null
      out.push({
        kind: 'perturbed',
        span: s,
        chars: [...noisy].map((c, i) => ({ c, changed: c !== orig[i] })),
      })
      p += orig.length
    } else {
      if (protectedText.slice(p, p + orig.length) !== orig) return null
      out.push({ kind: 'kept', text: orig, span: s })
      p += orig.length
    }
    o = s.end
  }
  const tail = original.slice(o)
  if (protectedText.slice(p) !== tail) return null
  if (tail) out.push({ kind: 'text', text: tail })
  return out
}

/** Split any text into plain text and `[TYPE_N]` placeholder chips (for chat "sent" views). */
export function placeholderSegments(text: string): { text: string; placeholder: boolean }[] {
  const out: { text: string; placeholder: boolean }[] = []
  const re = /\[([A-Z_]+)_\d+\]/g
  let last = 0
  for (const m of text.matchAll(re)) {
    const i = m.index ?? 0
    if (i > last) out.push({ text: text.slice(last, i), placeholder: false })
    out.push({ text: m[0], placeholder: true })
    last = i + m[0].length
  }
  if (last < text.length) out.push({ text: text.slice(last), placeholder: false })
  return out
}

/** "[PAN_1]" → "PAN" */
export function placeholderType(ph: string): string {
  return ph.replace(/^\[/, '').replace(/_\d+\]$/, '')
}

/**
 * View of a multi-message scan starting at `from` (an offset in `original` that falls
 * between spans, e.g. the start of the latest chat message). Returns null if unalignable.
 */
export function tailView(
  original: string, protectedText: string, spans: Span[], from: number,
): { original: string; protectedText: string; spans: Span[] } | null {
  let o = 0
  let p = 0
  for (const s of cleanSpans(spans)) {
    if (s.end > from) break
    p += s.start - o
    if (s.treatment === 'redacted') {
      const m = PLACEHOLDER.exec(protectedText.slice(p))
      if (!m) return null
      p += m[0].length
    } else {
      p += s.end - s.start
    }
    o = s.end
  }
  p += from - o
  return {
    original: original.slice(from),
    protectedText: protectedText.slice(p),
    spans: spans
      .filter((s) => s.start >= from)
      .map((s) => ({ ...s, start: s.start - from, end: s.end - from })),
  }
}

/**
 * Placeholder → real value, rebuilt on this device from the scan (the same mapping the backend used to
 * restore the reply). Empty if the texts cannot be aligned.
 */
export function restoreMap(original: string, protectedText: string, spans: Span[]): Record<string, string> {
  const map: Record<string, string> = {}
  for (const seg of protectedSegments(original, protectedText, spans) ?? []) {
    if (seg.kind === 'placeholder') map[seg.text] = original.slice(seg.span.start, seg.span.end)
  }
  return map
}
