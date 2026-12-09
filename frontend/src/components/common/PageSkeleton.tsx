import { Skeleton } from '@/components/ui/skeleton'

export function PageSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading page">
      <Skeleton className="mb-3 h-3 w-24" />
      <Skeleton className="mb-3 h-8 w-64" />
      <Skeleton className="mb-10 h-4 w-full max-w-lg" />
      <Skeleton className="h-72 rounded-xl" />
    </div>
  )
}
