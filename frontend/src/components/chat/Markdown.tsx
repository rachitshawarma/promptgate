import type { ReactNode } from 'react'

/** Inline **bold** and `code` only. Everything stays text (no HTML injection). */
function inline(text: string): ReactNode[] {
  const out: ReactNode[] = []
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g
  let last = 0
  let k = 0
  for (const m of text.matchAll(re)) {
    const i = m.index ?? 0
    if (i > last) out.push(text.slice(last, i))
    const tok = m[0]
    out.push(
      tok.startsWith('**') ? (
        <strong key={k++} className="font-semibold">{tok.slice(2, -2)}</strong>
      ) : (
        <code key={k++} className="rounded bg-white/[0.07] px-1 py-px font-mono text-[0.85em]">{tok.slice(1, -1)}</code>
      ),
    )
    last = i + tok.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

/** A tiny, safe Markdown subset for model replies: paragraphs, headings, lists, code fences. */
export function Markdown({ text }: { text: string }) {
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
          {code.join('\n')}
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
          {items.map((it, j) => <li key={j}>{inline(it)}</li>)}
        </List>,
      )
      continue
    }
    if (/^#{1,6}\s/.test(line)) {
      blocks.push(<p key={key++} className="font-semibold">{inline(line.replace(/^#+\s/, ''))}</p>)
      i++
      continue
    }
    if (!line.trim()) {
      i++
      continue
    }
    const para: string[] = []
    while (i < lines.length && lines[i].trim() && !/^(```|#{1,6}\s|\s*([-*]|\d+\.)\s+)/.test(lines[i])) {
      para.push(lines[i++])
    }
    blocks.push(<p key={key++}>{inline(para.join(' '))}</p>)
  }
  return <div className="space-y-3 text-base leading-relaxed break-words">{blocks}</div>
}
