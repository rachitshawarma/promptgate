import { motion } from 'framer-motion'
import type { ReactNode } from 'react'
import { ease } from '@/lib/theme'

export function PageTransition({ children }: { children: ReactNode }) {
  return (
    <motion.main
      id="main"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -4 }}
      transition={{ duration: 0.18, ease }}
      className="mx-auto w-full max-w-6xl px-4 py-10 sm:px-6 sm:py-14"
    >
      {children}
    </motion.main>
  )
}
