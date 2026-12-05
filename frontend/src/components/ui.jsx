import { motion, useReducedMotion } from 'motion/react'

export function cx(...parts) { return parts.filter(Boolean).join(' ') }

const variants = {
  primary: 'bg-brand-600 text-white hover:bg-brand-700 shadow-sm',
  secondary: 'bg-white text-slate-800 border border-slate-300 hover:bg-slate-50',
  danger: 'bg-rose-600 text-white hover:bg-rose-700',
  ghost: 'text-slate-700 hover:bg-slate-100',
}

export function Button({ variant = 'primary', className, loading, children, ...props }) {
  return (
    <button
      {...props}
      disabled={props.disabled || loading}
      className={cx('inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-60 min-h-10', variants[variant], className)}
    >
      {loading && <Spinner className="h-4 w-4" />}
      {children}
    </button>
  )
}

export function Spinner({ className = 'h-5 w-5' }) {
  return <span role="status" aria-label="Loading" className={cx('inline-block animate-spin rounded-full border-2 border-current border-t-transparent', className)} />
}

export function Card({ className, children, ...props }) {
  return <section {...props} className={cx('rounded-xl border border-slate-200 bg-white p-5 shadow-sm', className)}>{children}</section>
}

export function Field({ label, error, hint, id, children }) {
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium text-slate-800">{label}</label>
      {children}
      {hint && !error && <p className="mt-1 text-xs text-slate-600">{hint}</p>}
      {error && <p role="alert" className="mt-1 text-xs font-medium text-rose-700">{error}</p>}
    </div>
  )
}

export const inputClass = 'block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-500 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-600/30 min-h-10'

export function ErrorBanner({ children, onRetry }) {
  if (!children) return null
  return (
    <div role="alert" className="flex items-start justify-between gap-3 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900">
      <span>{children}</span>
      {onRetry && <button onClick={onRetry} className="shrink-0 font-semibold underline">Retry</button>}
    </div>
  )
}

export function Notice({ tone = 'info', children, title }) {
  const tones = { info: 'border-sky-200 bg-sky-50 text-sky-900', warn: 'border-amber-300 bg-amber-50 text-amber-950', success: 'border-emerald-200 bg-emerald-50 text-emerald-900' }
  return (
    <div role="status" className={cx('rounded-lg border px-4 py-3 text-sm', tones[tone])}>
      {title && <p className="font-semibold">{title}</p>}
      {children}
    </div>
  )
}

export function EmptyState({ title, children, action }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-10 text-center">
      <p className="text-base font-semibold text-slate-900">{title}</p>
      {children && <p className="mx-auto mt-1 max-w-md text-sm text-slate-600">{children}</p>}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  )
}

export function Loading({ label = 'Loading…' }) {
  return <div className="flex items-center justify-center gap-3 py-16 text-slate-600"><Spinner /><span className="text-sm">{label}</span></div>
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-600">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

/** Animated progress bar: fills from 0 on first render (instant when reduced motion is requested). */
export function ProgressBar({ value, color = '#4f46e5', label }) {
  const reduce = useReducedMotion()
  const pct = Math.max(0, Math.min(100, value ?? 0))
  return (
    <div role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100} aria-label={label} className="h-2.5 w-full overflow-hidden rounded-full bg-slate-200">
      <motion.div className="h-full rounded-full" style={{ background: color }} initial={{ width: reduce ? `${pct}%` : 0 }} animate={{ width: `${pct}%` }} transition={{ duration: reduce ? 0 : 0.8, ease: 'easeOut' }} />
    </div>
  )
}

export function Badge({ children, tone = 'slate' }) {
  const tones = { slate: 'bg-slate-100 text-slate-800', green: 'bg-emerald-100 text-emerald-900', red: 'bg-rose-100 text-rose-900', amber: 'bg-amber-100 text-amber-900', indigo: 'bg-indigo-100 text-indigo-900' }
  return <span className={cx('inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold', tones[tone])}>{children}</span>
}
