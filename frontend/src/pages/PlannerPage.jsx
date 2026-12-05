import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Button, Card, EmptyState, ErrorBanner, Loading, Notice, PageHeader, ProgressBar, cx } from '../components/ui'
import api, { errorMessage, fetchAll } from '../lib/api'
import { addDays, fmtDay, fmtMinutes, fromISO, startOfWeek, toISO, todayISO } from '../lib/dates'
import { useLoad } from '../lib/hooks'

const REASONS = {
  insufficient_capacity: 'Not enough available study time before the exam.',
  no_exam_date: 'No exam date set, so this subject is not scheduled.',
  exam_passed: 'The exam date is today or in the past.',
}

export default function PlannerPage() {
  const today = useLoad(() => api.get('/plan/today/').then((r) => r.data))
  const [weekStart, setWeekStart] = useState(() => toISO(startOfWeek(new Date())))
  const [selected, setSelected] = useState(todayISO())
  const week = useLoad(() => fetchAll('/sessions/', { date_from: weekStart, date_to: toISO(addDays(fromISO(weekStart), 6)) }), [weekStart])
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState(null)

  const refresh = useCallback(async () => { await Promise.all([today.reload(true), week.reload(true)]) }, [today, week])

  const generate = async () => {
    setBusy('generate'); setError(''); setNotice(null)
    try {
      const { data } = await api.post('/plan/generate/')
      setNotice({ tone: data.has_shortfall ? 'warn' : 'success', text: data.changed ? `Plan updated: ${data.sessions_created} sessions added, ${data.sessions_removed} replaced, ${data.sessions_kept} unchanged.` : 'Your plan is already up to date; nothing needed to change.' })
      await refresh()
    } catch (e) { setError(errorMessage(e)) } finally { setBusy('') }
  }

  const act = async (session, action) => {
    setBusy(`${action}-${session.id}`); setError(''); setNotice(null)
    try {
      const { data } = await api.post(`/sessions/${session.id}/${action}/`)
      if (action === 'skip' && data.replanned) setNotice({ tone: 'info', text: `Skipped “${session.topic_name}”. It was carried forward and the rest of your timetable was re-planned (${data.plan.sessions_created} new, ${data.plan.sessions_removed} replaced).` })
      await refresh()
    } catch (e) { setError(errorMessage(e)); await refresh() } finally { setBusy('') }
  }

  if (today.loading && !today.data) return <Loading label="Loading your plan…" />
  const t = today.data
  const summary = t?.summary
  const rec = t?.reconciled

  return (
    <>
      <PageHeader title="Planner" subtitle={t ? `Today is ${fmtDay(t.date, { weekday: 'long', day: 'numeric', month: 'long' })} (${t.timezone})` : ''}
        actions={<Button onClick={generate} loading={busy === 'generate'}>{t?.has_plan ? 'Regenerate plan' : 'Generate plan'}</Button>} />
      <div className="mb-4 space-y-3" aria-live="polite">
        <ErrorBanner onRetry={today.reload}>{today.error || error}</ErrorBanner>
        {rec?.missed_sessions > 0 && <Notice tone="warn" title="Missed sessions carried forward">{rec.missed_sessions} unfinished session(s) from a previous day were marked missed, their topics got a priority boost, and the remaining plan was regenerated.</Notice>}
        {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
      </div>

      {!t?.has_plan ? (
        <EmptyState title="No plan yet" action={<div className="flex gap-2"><Button onClick={generate} loading={busy === 'generate'}>Generate my plan</Button><Link to="/setup" className="inline-flex min-h-10 items-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-800">Review setup</Link></div>}>
          The planner needs at least one subject with topics, a future exam date and some weekly study hours.
        </EmptyState>
      ) : (
        <div className="space-y-6">
          <Shortfall summary={summary} />
          <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
            <TodayList data={t} busy={busy} onAct={act} />
            <WeekCalendar weekStart={weekStart} setWeekStart={setWeekStart} selected={selected} setSelected={setSelected} state={week} today={t.date} />
          </div>
        </div>
      )}
    </>
  )
}

function Shortfall({ summary }) {
  if (!summary) return null
  const problems = summary.subjects.filter((s) => s.unscheduled_minutes > 0 || s.revision_missing > 0 || s.reason)
  if (!problems.length && !summary.warnings.length) {
    return <Notice tone="success" title="Everything fits">All remaining study time is scheduled before your exams, including revision.</Notice>
  }
  return (
    <Card className="border-amber-300 bg-amber-50" aria-labelledby="shortfall-title">
      <h2 id="shortfall-title" className="text-base font-semibold text-amber-950">Schedule shortfall</h2>
      <p className="mt-1 text-sm text-amber-950">
        {summary.total_unscheduled_minutes > 0 && <>There is not enough time for <strong>{fmtMinutes(summary.total_unscheduled_minutes)}</strong> of study. </>}
        {summary.total_revision_missing_minutes > 0 && <><strong>{fmtMinutes(summary.total_revision_missing_minutes)}</strong> of planned revision could not be kept. </>}
        Add study hours, unblock dates, or move an exam date, then regenerate.
      </p>
      {summary.warnings.map((w) => <p key={w.code} className="mt-2 text-sm font-medium text-amber-950">⚠ {w.message}</p>)}
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[480px] text-sm">
          <thead><tr className="text-left text-xs uppercase tracking-wide text-amber-900"><th className="py-1 pr-3">Subject</th><th className="px-2">Needed</th><th className="px-2">Scheduled</th><th className="px-2">Unscheduled</th><th className="px-2">Revision missing</th></tr></thead>
          <tbody>
            {problems.map((s) => (
              <tr key={s.subject_id} className="border-t border-amber-200 align-top text-amber-950">
                <td className="py-2 pr-3 font-semibold">{s.name}{s.reason && <div className="text-xs font-normal">{REASONS[s.reason]}</div>}{s.topics.length > 0 && <div className="text-xs font-normal">{s.topics.map((x) => `${x.name} (${fmtMinutes(x.unscheduled_minutes)})`).join(', ')}</div>}</td>
                <td className="px-2">{fmtMinutes(s.required_minutes)}</td><td className="px-2">{fmtMinutes(s.scheduled_minutes)}</td>
                <td className="px-2 font-semibold">{fmtMinutes(s.unscheduled_minutes)}</td><td className="px-2 font-semibold">{fmtMinutes(s.revision_missing)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function TodayList({ data, busy, onAct }) {
  const sessions = data.sessions
  const pct = data.planned_minutes ? (data.completed_minutes / data.planned_minutes) * 100 : 0
  return (
    <Card aria-labelledby="today-title">
      <div className="flex items-baseline justify-between"><h2 id="today-title" className="text-lg font-semibold text-slate-900">Today’s tasks</h2><span className="text-sm text-slate-700">{fmtMinutes(data.completed_minutes)} / {fmtMinutes(data.planned_minutes)}</span></div>
      <div className="mt-2"><ProgressBar value={pct} label="Today's progress" /></div>
      {sessions.length === 0 ? <p className="mt-4 rounded-lg bg-slate-50 p-4 text-sm text-slate-700">Nothing is scheduled today. Enjoy the break, or check the calendar for upcoming sessions.</p> : (
        <ul className="mt-4 space-y-3">
          <AnimatePresence initial={false}>
            {sessions.map((s) => <TaskRow key={s.id} s={s} busy={busy} onAct={onAct} />)}
          </AnimatePresence>
        </ul>
      )}
    </Card>
  )
}

function TaskRow({ s, busy, onAct }) {
  const reduce = useReducedMotion()
  const planned = s.status === 'planned'
  return (
    <motion.li layout={reduce ? false : "position"} initial={reduce ? false : { opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
      className={cx('rounded-lg border p-3', s.status === 'completed' ? 'border-emerald-200 bg-emerald-50' : s.status === 'skipped' ? 'border-slate-200 bg-slate-50' : 'border-slate-200 bg-white')}>
      <div className="flex items-start gap-3">
        <span aria-hidden="true" className="mt-1.5 h-3 w-3 shrink-0 rounded-full" style={{ background: s.subject_color }} />
        <div className="min-w-0 flex-1">
          <p className={cx('font-semibold text-slate-900', s.status === 'skipped' && 'line-through decoration-slate-400')}>{s.topic_name}</p>
          <p className="text-xs text-slate-700">{s.subject_name} · {fmtMinutes(s.minutes)} {s.kind === 'revision' && <Badge tone="indigo">Revision</Badge>}</p>
        </div>
        {!planned && <Badge tone={s.status === 'completed' ? 'green' : 'amber'}>{s.status === 'completed' ? 'Done' : s.skip_source === 'expired' ? 'Missed' : 'Skipped'}</Badge>}
      </div>
      {planned && (
        <div className="mt-3 flex gap-2">
          <Button className="flex-1" loading={busy === `complete-${s.id}`} onClick={() => onAct(s, 'complete')} aria-label={`Complete ${s.topic_name}`}>✓ Complete</Button>
          <Button variant="secondary" className="flex-1" loading={busy === `skip-${s.id}`} onClick={() => onAct(s, 'skip')} aria-label={`Skip ${s.topic_name}`}>Skip</Button>
        </div>
      )}
    </motion.li>
  )
}

function WeekCalendar({ weekStart, setWeekStart, selected, setSelected, state, today }) {
  const reduce = useReducedMotion()
  const days = Array.from({ length: 7 }, (_, i) => toISO(addDays(fromISO(weekStart), i)))
  const byDay = Object.fromEntries(days.map((d) => [d, []]))
  ;(state.data || []).forEach((s) => byDay[s.date]?.push(s))
  const shift = (n) => { const next = toISO(addDays(fromISO(weekStart), n * 7)); setWeekStart(next); setSelected(next) }
  const detail = byDay[selected] || []

  return (
    <Card aria-labelledby="week-title">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 id="week-title" className="text-lg font-semibold text-slate-900">Week of {fmtDay(weekStart, { day: 'numeric', month: 'short' })}</h2>
        <div className="flex gap-1">
          <Button variant="secondary" aria-label="Previous week" onClick={() => shift(-1)}>‹</Button>
          <Button variant="secondary" onClick={() => { setWeekStart(toISO(startOfWeek(new Date()))); setSelected(todayISO()) }}>Today</Button>
          <Button variant="secondary" aria-label="Next week" onClick={() => shift(1)}>›</Button>
        </div>
      </div>
      <ErrorBanner onRetry={state.reload}>{state.error}</ErrorBanner>
      {state.loading && !state.data ? <Loading /> : (
        <>
          <div data-lenis-prevent className="grid grid-cols-7 gap-1.5 overflow-x-auto" role="group" aria-label="Weekly calendar">
            {days.map((d) => {
              const list = byDay[d]
              const total = list.reduce((s, x) => s + x.minutes, 0)
              const done = list.filter((x) => x.status === 'completed').length
              return (
                <button key={d} onClick={() => setSelected(d)} aria-pressed={selected === d} aria-label={`${fmtDay(d, { weekday: 'long', day: 'numeric', month: 'long' })}: ${list.length} sessions, ${fmtMinutes(total)}`}
                  className={cx('relative flex min-h-28 min-w-[3.25rem] flex-col rounded-lg border p-1.5 text-left transition-colors', d === today ? 'border-brand-600' : 'border-slate-200', selected === d ? 'bg-brand-50' : 'bg-white hover:bg-slate-50')}>
                  {selected === d && <motion.span layoutId="week-sel" className="pointer-events-none absolute inset-0 rounded-lg ring-2 ring-brand-600" transition={reduce ? { duration: 0 } : { type: 'spring', stiffness: 500, damping: 35 }} />}
                  <span className="text-[11px] font-medium uppercase text-slate-600">{fmtDay(d, { weekday: 'short' })}</span>
                  <span className="text-base font-bold text-slate-900">{fromISO(d).getDate()}</span>
                  <span className="mt-1 flex flex-wrap gap-0.5">{list.slice(0, 6).map((x) => <span key={x.id} className={cx('h-2 w-2 rounded-full', x.status === 'skipped' && 'opacity-30')} style={{ background: x.subject_color }} />)}</span>
                  <span className="mt-auto text-[11px] text-slate-700">{total ? fmtMinutes(total) : '–'}{list.length > 0 && <span className="block">{done}/{list.length} ✓</span>}</span>
                </button>
              )
            })}
          </div>
          <div className="mt-4">
            <h3 className="mb-2 text-sm font-semibold text-slate-900">{fmtDay(selected, { weekday: 'long', day: 'numeric', month: 'long' })}</h3>
            {detail.length === 0 ? <p className="text-sm text-slate-700">No sessions on this day.</p> : (
              <ul className="divide-y divide-slate-100">
                {detail.map((s) => (
                  <li key={s.id} className="flex items-center gap-3 py-2 text-sm">
                    <span aria-hidden="true" className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: s.subject_color }} />
                    <span className="min-w-0 flex-1"><span className="font-medium text-slate-900">{s.topic_name}</span> <span className="text-slate-700">· {s.subject_name}</span></span>
                    {s.kind === 'revision' && <Badge tone="indigo">Revision</Badge>}
                    <span className="text-slate-800">{fmtMinutes(s.minutes)}</span>
                    <Badge tone={s.status === 'completed' ? 'green' : s.status === 'skipped' ? 'amber' : 'slate'}>{s.status === 'skipped' && s.skip_source === 'expired' ? 'missed' : s.status}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </Card>
  )
}
