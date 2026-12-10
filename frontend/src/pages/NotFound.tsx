import { Link } from 'react-router'
import { Compass } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { usePageTitle } from '@/hooks/usePageTitle'
import { EmptyState } from '@/components/common/EmptyState'

export default function NotFound() {
  usePageTitle('Page not found')
  return (
    <div className="pg-card">
      <EmptyState icon={Compass} title="Page not found" description="That address doesn't exist in PromptGate.">
        <Button asChild>
          <Link to="/">Back to home</Link>
        </Button>
      </EmptyState>
    </div>
  )
}
