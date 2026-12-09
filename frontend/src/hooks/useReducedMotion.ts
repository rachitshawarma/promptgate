import { useReducedMotion as useFramerReducedMotion } from 'framer-motion'

/** Boolean wrapper around Framer's reduced-motion hook. */
export function useReducedMotion(): boolean {
  return useFramerReducedMotion() ?? false
}
