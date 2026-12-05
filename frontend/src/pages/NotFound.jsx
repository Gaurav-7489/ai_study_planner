import { Link } from 'react-router-dom'
import { EmptyState } from '../components/ui'

export default function NotFound() {
  return <EmptyState title="Page not found" action={<Link to="/" className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white">Back to dashboard</Link>}>The page you are looking for does not exist.</EmptyState>
}
