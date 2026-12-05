import { motion, useReducedMotion } from 'motion/react'
import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Button, ErrorBanner, Field, inputClass } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { errorMessage, fieldErrors } from '../lib/api'

function Shell({ title, subtitle, children, footer }) {
  const reduce = useReducedMotion()
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="hidden bg-gradient-to-br from-brand-700 via-brand-600 to-indigo-500 p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="flex items-center gap-2 text-lg font-bold"><span className="grid h-9 w-9 place-items-center rounded-lg bg-white/20">AI</span>Study Planner</div>
        <div>
          <h2 className="text-4xl font-bold leading-tight">Study smarter, not longer.</h2>
          <p className="mt-4 max-w-md text-indigo-100">Enter your subjects, exam dates and free hours. Get a daily timetable that adapts when you miss a session or struggle on a quiz.</p>
        </div>
        <p className="text-sm text-indigo-200">BCA final-year project</p>
      </div>
      <div className="flex items-center justify-center px-4 py-10">
        <motion.div className="w-full max-w-md" initial={reduce ? false : { opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }}>
          <h1 className="text-2xl font-bold text-slate-900">{title}</h1>
          <p className="mt-1 text-sm text-slate-600">{subtitle}</p>
          <div className="mt-6">{children}</div>
          <p className="mt-6 text-center text-sm text-slate-600">{footer}</p>
        </motion.div>
      </div>
    </div>
  )
}

export function LoginPage() {
  const { login, startDemo } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [form, setForm] = useState({ email: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault(); setError(''); setBusy(true)
    try { await login(form.email, form.password); navigate(location.state?.from || '/', { replace: true }) }
    catch (err) { setError(errorMessage(err, 'Could not sign in.')) }
    finally { setBusy(false) }
  }

  return (
    <Shell title="Welcome back" subtitle="Sign in to see today's plan." footer={<>New here? <Link className="font-semibold text-brand-700 underline" to="/register">Create an account</Link></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <ErrorBanner>{error}</ErrorBanner>
        <Field label="Email" id="email"><input id="email" type="email" autoComplete="email" required className={inputClass} value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
        <Field label="Password" id="password"><input id="password" type="password" autoComplete="current-password" required className={inputClass} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
        <Button type="submit" loading={busy} className="w-full">Sign in</Button>
        <button type="button" onClick={() => { startDemo(); navigate('/', { replace: true }) }}
          className="w-full rounded-lg px-3 py-2 text-sm font-semibold text-slate-600 hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600">
          Skip &mdash; preview the demo
        </button>
      </form>
    </Shell>
  )
}

export function RegisterPage() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ first_name: '', email: '', password: '', timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC' })
  const [errors, setErrors] = useState({})
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault(); setError(''); setErrors({}); setBusy(true)
    try { await register(form); navigate('/setup', { replace: true }) }
    catch (err) { setErrors(fieldErrors(err)); setError(Object.keys(fieldErrors(err)).length ? 'Please fix the highlighted fields.' : errorMessage(err)) }
    finally { setBusy(false) }
  }

  return (
    <Shell title="Create your account" subtitle="Student accounts are free. Takes less than a minute." footer={<>Already registered? <Link className="font-semibold text-brand-700 underline" to="/login">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <ErrorBanner>{error}</ErrorBanner>
        <Field label="Your name" id="first_name" error={errors.first_name}><input id="first_name" autoComplete="given-name" className={inputClass} value={form.first_name} onChange={set('first_name')} /></Field>
        <Field label="Email" id="email" error={errors.email}><input id="email" type="email" autoComplete="email" required className={inputClass} value={form.email} onChange={set('email')} /></Field>
        <Field label="Password" id="password" error={errors.password} hint="At least 8 characters, not too common."><input id="password" type="password" autoComplete="new-password" required className={inputClass} value={form.password} onChange={set('password')} /></Field>
        <Field label="Timezone" id="timezone" error={errors.timezone} hint="Used to decide when your study day starts and ends."><input id="timezone" className={inputClass} value={form.timezone} onChange={set('timezone')} /></Field>
        <Button type="submit" loading={busy} className="w-full">Create account</Button>
      </form>
    </Shell>
  )
}
