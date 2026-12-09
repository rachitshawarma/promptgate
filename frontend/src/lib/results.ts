import type { ResultFile } from './types'

/** Normalised result sections. Unknown shapes are kept as `raw` so nothing is hidden. */
export type ResultSection =
  | { kind: 'baselines'; file: string; title: string; note: string; rows: Record<string, unknown>[] }
  | { kind: 'ablation'; file: string; title: string; note: string; rows: Record<string, unknown>[] }
  | { kind: 'per_type'; file: string; title: string; note: string; rows: Record<string, unknown>[] }
  | { kind: 'language'; file: string; title: string; note: string; rows: Record<string, unknown>[] }
  | { kind: 'epsilon_sweep'; file: string; title: string; note: string; points: Record<string, unknown>[] }
  | { kind: 'raw'; file: string; title: string; note: string; data: unknown }

type Obj = Record<string, unknown>

const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v)
const objArray = (v: unknown): Obj[] | null =>
  Array.isArray(v) && v.length > 0 && v.every(isObj) ? (v as Obj[]) : null

function classify(file: string, key: string | null, value: unknown): ResultSection | null {
  const obj = isObj(value) ? value : null
  const title = obj && typeof obj.title === 'string' ? obj.title : ''
  const note = obj && typeof obj.note === 'string' ? obj.note : ''
  const kind = (obj && typeof obj.kind === 'string' ? obj.kind : key) ?? ''
  const rows = objArray(obj ? (obj.rows ?? obj.points) : value)
  if (!rows) return null

  const has = (k: string) => rows.every((r) => k in r)
  if (kind.includes('epsilon') || has('epsilon')) {
    return { kind: 'epsilon_sweep', file, title, note, points: rows }
  }
  if (kind.includes('language') || has('english_f1') || has('hinglish_f1')) {
    return { kind: 'language', file, title, note, rows }
  }
  if (kind.includes('ablation')) return { kind: 'ablation', file, title, note, rows }
  if (kind.includes('per_type')) return { kind: 'per_type', file, title, note, rows }
  if (kind.includes('baseline') || has('f1')) {
    return { kind: 'baselines', file, title, note, rows }
  }
  return null
}

export function normaliseResults(files: ResultFile[]): ResultSection[] {
  const out: ResultSection[] = []
  for (const f of files) {
    const direct = classify(f.file, null, f.data)
    if (direct) {
      out.push(direct)
      continue
    }
    // A bundle such as { baselines: [...], language: {...}, epsilon_sweep: [...] }
    if (isObj(f.data)) {
      const parts = Object.entries(f.data)
        .map(([k, v]) => classify(f.file, k, v))
        .filter((s): s is ResultSection => s !== null)
      if (parts.length) {
        out.push(...parts)
        continue
      }
    }
    const meta = isObj(f.data) ? f.data : null
    out.push({
      kind: 'raw', file: f.file, data: f.data,
      title: meta && typeof meta.title === 'string' ? meta.title : '',
      note: meta && typeof meta.note === 'string' ? meta.note : '',
    })
  }
  return out
}

export function labelOf(row: Obj): string {
  const v = row.system ?? row.name ?? row.model ?? row.method ?? row.label
  return typeof v === 'string' ? v : JSON.stringify(v ?? '')
}

export function numericKeys(rows: Obj[], exclude: string[] = []): string[] {
  const keys = new Set<string>()
  rows.forEach((r) => Object.entries(r).forEach(([k, v]) => {
    if (typeof v === 'number' && !exclude.includes(k)) keys.add(k)
  }))
  return [...keys]
}

export function isPromptGate(label: string): boolean {
  return /promptgate/i.test(label)
}
