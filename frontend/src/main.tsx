import { StrictMode, Suspense, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider } from 'react-router'
import './index.css'
import App from './App.tsx'
import { Toaster } from '@/components/ui/sonner'
import { TooltipProvider } from '@/components/ui/tooltip'
import { HealthProvider } from '@/hooks/HealthProvider'
import Home from '@/pages/Home'
import NotFound from '@/pages/NotFound'
import { PageSkeleton } from '@/components/common/PageSkeleton'

import { Audit, Chat, Playground, PolicyPage, Results } from '@/pages/lazy'

const page = (node: ReactNode) => <Suspense fallback={<PageSkeleton />}>{node}</Suspense>

const router = createBrowserRouter([
  {
    path: '/',
    element: <App />,
    children: [
      { index: true, element: <Home /> },
      { path: 'playground', element: page(<Playground />) },
      { path: 'chat', element: page(<Chat />) },
      { path: 'audit', element: page(<Audit />) },
      { path: 'policy', element: page(<PolicyPage />) },
      { path: 'results', element: page(<Results />) },
      { path: '*', element: <NotFound /> },
    ],
  },
])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <HealthProvider>
      <TooltipProvider delayDuration={150}>
        <RouterProvider router={router} />
        <Toaster position="bottom-right" />
      </TooltipProvider>
    </HealthProvider>
  </StrictMode>,
)
