import { Card, PageHeader } from '../components/ui'
import { useAuth } from '../context/AuthContext'

export default function HomePage() {
  const { user } = useAuth()
  return (
    <>
      <PageHeader title={`Hello, ${user.first_name || user.email}`} subtitle="Your study dashboard will fill up as you add subjects and take quizzes." />
      <Card><p className="text-sm text-slate-700">Signed in as <strong>{user.email}</strong> ({user.role}), timezone <strong>{user.timezone}</strong>.</p></Card>
    </>
  )
}
