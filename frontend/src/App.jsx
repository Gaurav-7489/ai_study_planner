import { Route, Routes } from 'react-router-dom'
import { GuestOnly, RequireAdmin, RequireAuth } from './components/Guards'
import Layout from './components/Layout'
import { LoginPage, RegisterPage } from './pages/AuthPages'
import AdminPage from './pages/AdminPage'
import DashboardPage from './pages/DashboardPage'
import NotFound from './pages/NotFound'
import PlannerPage from './pages/PlannerPage'
import QuizzesPage from './pages/QuizzesPage'
import ProfilePage from './pages/ProfilePage'
import SetupPage from './pages/SetupPage'

export default function App() {
  return (
    <Routes>
      <Route element={<GuestOnly />}>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
      </Route>
      <Route element={<RequireAuth />}>
        <Route element={<Layout />}>
          <Route index element={<DashboardPage />} />
          <Route path="setup" element={<SetupPage />} />
          <Route path="planner" element={<PlannerPage />} />
          <Route path="quizzes" element={<QuizzesPage />} />
          <Route element={<RequireAdmin />}>
            <Route path="admin" element={<AdminPage />} />
          </Route>
          <Route path="profile" element={<ProfilePage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Route>
    </Routes>
  )
}
