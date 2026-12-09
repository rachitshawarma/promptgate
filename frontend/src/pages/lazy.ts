import { lazy } from 'react'

// Heavier pages (charts, editors) load on demand to keep the first load small.
export const Playground = lazy(() => import('./Playground'))
export const Chat = lazy(() => import('./Chat'))
export const Audit = lazy(() => import('./Audit'))
export const PolicyPage = lazy(() => import('./Policy'))
export const Results = lazy(() => import('./Results'))
