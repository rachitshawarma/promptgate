import { alpha, entityColor } from '@/lib/theme'
import { placeholderType } from '@/lib/segments'

/** `[PAN_1]` rendered as a solid typed chip. */
export function PlaceholderChip({ text }: { text: string }) {
  const color = entityColor(placeholderType(text))
  return (
    <span
      className="mx-px inline-flex items-center rounded-[5px] border px-1.5 py-px align-baseline font-mono text-[11.5px] leading-5 font-medium"
      style={{ color, borderColor: alpha(color, 0.45), background: alpha(color, 0.14) }}
    >
      {text}
    </span>
  )
}
