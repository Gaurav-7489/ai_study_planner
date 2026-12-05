import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router-dom'
import { GuestOnly, RequireAdmin, RequireAuth } from './components/Guards'
import Layout from './components/Layout'
import { Loading } from './components/ui'
import { LoginPage, RegisterPage } from './pages/AuthPages'
import NotFound from './pages/NotFound'
import PlannerPage from './pages/PlannerPage'
import QuizzesPage from './pages/QuizzesPage'
import ProfilePage from './pages/ProfilePage'
import SetupPage from './pages/SetupPage'

const AdminPage = lazy(() => import('./pages/AdminPage'))
const DashboardPage = lazy(() => import('./pages/DashboardPage'))

export default function App() {
  return (
    <Routes>
      <Route element={<GuestOnly />}>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
      </Route>
      <Route element={<RequireAuth />}>
        <Route element={<Layout />}>
          <Route index element={<Suspense fallback={<Loading />}><DashboardPage /></Suspense>} />
          <Route path="setup" element={<SetupPage />} />
          <Route path="planner" element={<PlannerPage />} />
          <Route path="quizzes" element={<QuizzesPage />} />
          <Route element={<RequireAdmin />}>
            <Route path="admin" element={<Suspense fallback={<Loading />}><AdminPage /></Suspense>} />
          </Route>
          <Route path="profile" element={<ProfilePage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Route>
    </Routes>
  )
}
