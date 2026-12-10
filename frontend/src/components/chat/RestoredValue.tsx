import { colors, alpha } from '@/lib/theme'

/**
 * A real value that PromptGate put back into the reply on this device.
 * The model itself only ever saw the placeholder.
 */
export function RestoredValue({ value, placeholder }: { value: string; placeholder: string }) {
  const hint = `Restored on this device. The model only saw ${placeholder}.`
  return (
    <span
      data-testid="restored-value"
      title={hint}
      aria-label={`${value} (${hint})`}
      className="rounded-[4px] px-1 py-px"
      style={{ background: alpha(colors.brand, 0.12), boxShadow: `inset 0 -2px 0 ${alpha(colors.brand, 0.7)}` }}
    >
      {value}
    </span>
  )
}
