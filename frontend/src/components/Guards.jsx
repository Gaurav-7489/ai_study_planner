import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { Loading } from './ui'

export function RequireAuth() {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <div className="grid min-h-screen place-items-center"><Loading label="Restoring your session…" /></div>
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return <Outlet />
}

export function RequireAdmin() {
  const { isAdmin } = useAuth()
  return isAdmin ? <Outlet /> : <Navigate to="/" replace />
}

export function GuestOnly() {
  const { user, loading } = useAuth()
  if (loading) return <div className="grid min-h-screen place-items-center"><Loading /></div>
  const { pathname } = useLocation()
  // A fresh registration goes straight to setup; a returning sign-in goes to the dashboard.
  return user ? <Navigate to={pathname === '/register' ? '/setup' : '/'} replace /> : <Outlet />
}
