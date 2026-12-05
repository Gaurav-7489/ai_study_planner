import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet } from 'react-router-dom'
import { isDemo } from '../lib/demo'
import { useAuth } from '../context/AuthContext'
import { cx } from './ui'
import { PageTransition, SmoothScroll } from './MotionKit'

const icons = {
  home: 'M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10',
  setup: 'M4 6h16M4 12h16M4 18h10',
  plan: 'M8 3v4M16 3v4M4 9h16M5 5h14a1 1 0 011 1v14a1 1 0 01-1 1H5a1 1 0 01-1-1V6a1 1 0 011-1z',
  quiz: 'M9 9a3 3 0 115 2c-1 1-2 1.5-2 3M12 18h.01M12 22a10 10 0 100-20 10 10 0 000 20z',
  chart: 'M4 20V10M10 20V4M16 20v-8M22 20H2',
  admin: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3z',
  user: 'M20 21a8 8 0 10-16 0M12 13a5 5 0 100-10 5 5 0 000 10z',
}

function Icon({ name }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d={icons[name]} />
    </svg>
  )
}

export const NAV = [
  { to: '/', label: 'Dashboard', icon: 'chart', end: true },
  { to: '/setup', label: 'Syllabus & setup', icon: 'setup' },
  { to: '/planner', label: 'Planner', icon: 'plan' },
  { to: '/quizzes', label: 'Quizzes', icon: 'quiz' },
  { to: '/profile', label: 'Profile', icon: 'user' },
  { to: '/admin', label: 'Admin', icon: 'admin', admin: true },
]

function NavItems({ onNavigate, items }) {
  const reduce = useReducedMotion()
  return (
    <nav aria-label="Main" className="flex flex-col gap-1">
      {items.map((item) => (
        <NavLink key={item.to} to={item.to} end={item.end} onClick={onNavigate}
          className={({ isActive }) => cx('relative flex min-h-11 items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors', isActive ? 'text-brand-700' : 'text-slate-700 hover:bg-slate-100')}>
          {({ isActive }) => (
            <>
              {isActive && (
                <motion.span layoutId="nav-indicator" className="absolute inset-0 -z-0 rounded-lg bg-brand-100"
                  transition={reduce ? { duration: 0 } : { type: 'spring', stiffness: 420, damping: 36 }} />
              )}
              <span className="relative z-10 flex items-center gap-3"><Icon name={item.icon} />{item.label}</span>
            </>
          )}
        </NavLink>
      ))}
    </nav>
  )
}

function Brand() {
  return (
    <div className="flex items-center gap-2 px-3 py-2">
      <span aria-hidden="true" className="grid h-8 w-8 place-items-center rounded-lg bg-brand-600 text-sm font-bold text-white">AI</span>
      <span className="text-base font-bold tracking-tight text-slate-900">Study Planner</span>
    </div>
  )
}

export default function Layout() {
  const { user, logout, isAdmin } = useAuth()
  const [open, setOpen] = useState(false)
  const items = NAV.filter((i) => !i.admin || isAdmin)

  useEffect(() => {
    if (!open) return undefined
    const onKey = (e) => e.key === 'Escape' && setOpen(false)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  const footer = (
    <div className="border-t border-slate-200 pt-3">
      <p className="truncate px-3 text-sm font-semibold text-slate-900">{user?.first_name || user?.email}</p>
      <p className="truncate px-3 text-xs text-slate-600">{user?.email} · {user?.role}</p>
      <button onClick={logout} className="mt-2 w-full rounded-lg px-3 py-2 text-left text-sm font-medium text-slate-700 hover:bg-slate-100">Sign out</button>
    </div>
  )

  return (
    <div className="min-h-screen lg:flex">
      <SmoothScroll />
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2">Skip to content</a>

      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col lg:justify-between lg:p-4">
        <div className="space-y-4"><Brand /><NavItems items={items} /></div>
        {footer}
      </aside>

      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-white px-4 py-2 lg:hidden">
        <Brand />
        <button aria-label="Open menu" aria-expanded={open} onClick={() => setOpen(true)} className="grid h-11 w-11 place-items-center rounded-lg hover:bg-slate-100">
          <svg aria-hidden="true" viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M4 7h16M4 12h16M4 17h16" /></svg>
        </button>
      </header>

      <AnimatePresence>
        {open && (
          <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
            <motion.div className="absolute inset-0 bg-slate-900/40" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setOpen(false)} />
            <motion.aside data-lenis-prevent className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col justify-between overflow-y-auto bg-white p-4 shadow-xl"
              initial={{ x: '-100%' }} animate={{ x: 0 }} exit={{ x: '-100%' }} transition={{ type: 'tween', duration: 0.2 }}>
              <div className="space-y-4"><Brand /><NavItems items={items} onNavigate={() => setOpen(false)} /></div>
              {footer}
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      <main id="main" className="min-w-0 flex-1 px-4 py-6 sm:px-6 lg:px-10 lg:py-8">
        <div className="mx-auto max-w-6xl">
          {isDemo() && (
            <p role="status" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
              Demo preview: sample data, read-only. <Link to="/register" onClick={logout} className="font-semibold underline">Create an account</Link> to plan your own study.
            </p>
          )}<PageTransition><Outlet /></PageTransition></div>
      </main>
    </div>
  )
}
