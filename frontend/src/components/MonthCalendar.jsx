import { motion, useReducedMotion } from 'motion/react'
import { useMemo, useState } from 'react'
import { addDays, fromISO, startOfWeek, toISO, todayISO } from '../lib/dates'
import { cx } from './ui'

/**
 * Month grid with an animated selection ring. `marked` is a Set/array of ISO dates;
 * `tone(iso)` may return a CSS class for extra marking; `onSelect(iso)` fires on click/Enter.
 * Fully keyboard operable: every day is a real <button>.
 */
export default function MonthCalendar({ marked = [], selected, onSelect, renderBadge, minDate, label = 'Calendar' }) {
  const reduce = useReducedMotion()
  const [cursor, setCursor] = useState(() => { const d = selected ? fromISO(selected) : new Date(); return new Date(d.getFullYear(), d.getMonth(), 1) })
  const markedSet = useMemo(() => new Set(marked), [marked])
  const todayStr = todayISO()
  const gridStart = startOfWeek(cursor)
  const days = Array.from({ length: 42 }, (_, i) => addDays(gridStart, i))
  const shift = (n) => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() + n, 1))

  return (
    <div role="group" aria-label={label} className="w-full max-w-md select-none">
      <div className="mb-2 flex items-center justify-between">
        <button type="button" aria-label="Previous month" onClick={() => shift(-1)} className="grid h-9 w-9 place-items-center rounded-lg hover:bg-slate-100">‹</button>
        <p className="text-sm font-semibold text-slate-900" aria-live="polite">{cursor.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })}</p>
        <button type="button" aria-label="Next month" onClick={() => shift(1)} className="grid h-9 w-9 place-items-center rounded-lg hover:bg-slate-100">›</button>
      </div>
      <div className="grid grid-cols-7 gap-1 text-center text-xs font-medium text-slate-600">
        {['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'].map((d) => <div key={d} className="py-1">{d}</div>)}
      </div>
      <div className="grid grid-cols-7 gap-1">
        {days.map((d) => {
          const iso = toISO(d)
          const inMonth = d.getMonth() === cursor.getMonth()
          const isMarked = markedSet.has(iso)
          const isSel = selected === iso
          const disabled = minDate && iso < minDate
          return (
            <button key={iso} type="button" disabled={disabled} onClick={() => onSelect?.(iso)} aria-pressed={isMarked || isSel}
              aria-label={d.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }) + (isMarked ? ', marked' : '')}
              className={cx('relative flex h-11 flex-col items-center justify-center rounded-lg text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-35',
                inMonth ? 'text-slate-900' : 'text-slate-400', isMarked ? 'bg-rose-100 font-semibold text-rose-900' : 'hover:bg-slate-100', iso === todayStr && 'ring-1 ring-brand-600')}>
              {isSel && <motion.span layoutId={`sel-${label}`} className="absolute inset-0 rounded-lg ring-2 ring-brand-600" transition={reduce ? { duration: 0 } : { type: 'spring', stiffness: 500, damping: 35 }} />}
              <motion.span key={String(isMarked)} initial={reduce ? false : { scale: 0.7 }} animate={{ scale: 1 }} transition={{ type: 'spring', stiffness: 500, damping: 18 }}>{d.getDate()}</motion.span>
              {renderBadge?.(iso)}
            </button>
          )
        })}
      </div>
    </div>
  )
}
