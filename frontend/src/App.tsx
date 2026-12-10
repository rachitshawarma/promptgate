import { useEffect } from 'react'
import { useLocation, useOutlet } from 'react-router'
import { BackendBanner } from '@/components/layout/BackendBanner'
import { Footer } from '@/components/layout/Footer'
import { Navbar } from '@/components/layout/Navbar'
import { PageTransition } from '@/components/common/PageTransition'

/** App shell: background, navigation, offline banner, animated page outlet. */
export default function App() {
  const location = useLocation()
  const outlet = useOutlet()

  useEffect(() => {
    window.scrollTo({ top: 0 })
  }, [location.pathname])

  return (
    <div className="relative flex min-h-dvh flex-col overflow-x-clip">
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10">
        <div className="pg-grid absolute inset-0" />
        <div className="pg-noise absolute inset-0" />
      </div>
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-brand px-3 py-2 text-brand-fg focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to content
      </a>
      <Navbar />
      <BackendBanner />
      {/* No exit animation: the new page appears at once, so nothing jumps while the old one fades. */}
      <PageTransition key={location.pathname}>{outlet}</PageTransition>
      <Footer />
    </div>
  )
}
