import type { ReactNode } from 'react'
import { PlaceholderChip } from '@/components/scan/PlaceholderChip'
import { RestoredValue } from './RestoredValue'

/**
 * How `[TYPE_N]` placeholders in the text are shown:
 * - `restore` maps a placeholder to the real value, which is shown marked as "restored on this device";
 * - `raw` shows every placeholder as a chip (exactly what the model wrote);
 * - neither: plain text.
 */
interface PlaceholderMode {
  restore?: Record<string, string>
  raw?: boolean
}

const PLACEHOLDER = /(\[[A-Z_]+_\d+\])/g

function withPlaceholders(text: string, mode: PlaceholderMode, key: string): ReactNode[] {
  if (!mode.raw && !mode.restore) return [text]
  return text.split(PLACEHOLDER).map((part, i) => {
    if (i % 2 === 0) return part
    if (mode.raw) return <PlaceholderChip key={`${key}-${i}`} text={part} />
    const value = mode.restore?.[part]
    return value ? <RestoredValue key={`${key}-${i}`} value={value} placeholder={part} /> : part
  })
}

/** Inline **bold** and `code` only. Everything stays text (no HTML injection). */
function inline(text: string, mode: PlaceholderMode): ReactNode[] {
  const out: ReactNode[] = []
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g
  let last = 0
  let k = 0
  for (const m of text.matchAll(re)) {
    const i = m.index ?? 0
    if (i > last) out.push(...withPlaceholders(text.slice(last, i), mode, `t${k++}`))
    const tok = m[0]
    out.push(
      tok.startsWith('**') ? (
        <strong key={`b${k++}`} className="font-semibold">{withPlaceholders(tok.slice(2, -2), mode, `s${k}`)}</strong>
      ) : (
        <code key={`c${k++}`} className="rounded bg-white/[0.07] px-1 py-px font-mono text-[0.85em]">
          {withPlaceholders(tok.slice(1, -1), mode, `c${k}`)}
        </code>
      ),
    )
    last = i + tok.length
  }
  if (last < text.length) out.push(...withPlaceholders(text.slice(last), mode, `t${k++}`))
  return out
}

/** A tiny, safe Markdown subset for model replies: paragraphs, headings, lists, code fences. */
export function Markdown({ text, restore, raw }: { text: string } & PlaceholderMode) {
  const mode: PlaceholderMode = { restore, raw }
  const blocks: ReactNode[] = []
  const lines = text.replace(/\r\n/g, '\n').split('\n')
  let i = 0
  let key = 0
  while (i < lines.length) {
    const line = lines[i]
    if (line.startsWith('```')) {
      const code: string[] = []
      i++
      while (i < lines.length && !lines[i].startsWith('```')) code.push(lines[i++])
      i++
      blocks.push(
        <pre key={key++} className="overflow-x-auto rounded-lg border border-line bg-black/30 p-3 font-mono text-sm leading-6">
          {withPlaceholders(code.join('\n'), mode, `pre${key}`)}
        </pre>,
      )
      continue
    }
    if (/^\s*([-*]|\d+\.)\s+/.test(line)) {
      const ordered = /^\s*\d+\./.test(line)
      // Keep the model's own numbering: lists separated by blank lines must not all restart at 1.
      const start = ordered ? Number(/^\s*(\d+)\./.exec(line)?.[1] ?? 1) : undefined
      const items: string[] = []
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*([-*]|\d+\.)\s+/, ''))
        i++
      }
      const List = ordered ? 'ol' : 'ul'
      blocks.push(
        <List key={key++} start={start !== 1 ? start : undefined} className={ordered ? 'list-decimal space-y-1 pl-5' : 'list-disc space-y-1 pl-5'}>
          {items.map((it, j) => <li key={j}>{inline(it, mode)}</li>)}
        </List>,
      )
      continue
    }
    if (/^#{1,6}\s/.test(line)) {
      blocks.push(<p key={key++} className="font-semibold">{inline(line.replace(/^#+\s/, ''), mode)}</p>)
      i++
      continue
    }
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      blocks.push(<hr key={key++} className="border-line" />)
      i++
      continue
    }
    if (!line.trim()) {
      i++
      continue
    }
    const para: string[] = []
    while (i < lines.length && lines[i].trim() && !/^(```|#{1,6}\s|\s*([-*]|\d+\.)\s+|\s*(-{3,}|\*{3,}|_{3,})\s*$)/.test(lines[i])) {
      para.push(lines[i++])
    }
    blocks.push(<p key={key++}>{inline(para.join(' '), mode)}</p>)
  }
  return <div className="space-y-3 text-base leading-relaxed break-words">{blocks}</div>
}
