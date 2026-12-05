import { animate, useMotionValue, useReducedMotion } from 'motion/react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Reveal } from '../components/MotionKit'
import { Badge, Card, EmptyState, ErrorBanner, Loading, PageHeader, ProgressBar } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import api from '../lib/api'
import { countdownLabel, fmtDay, fmtMinutes } from '../lib/dates'
import { useLoad } from '../lib/hooks'

const BRAND = '#4f46e5'
const GRID = '#e2e8f0'
const AXIS = { fontSize: 12, fill: '#475569' }

function CountUp({ value, decimals = 0, suffix = '' }) {
  const reduce = useReducedMotion()
  const mv = useMotionValue(0)
  const [animated, setAnimated] = useState(0)
  useEffect(() => {
    if (reduce) return undefined
    const controls = animate(mv, value, { duration: 0.9, ease: 'easeOut', onUpdate: setAnimated })
    return () => controls.stop()
  }, [value, reduce, mv])
  return <span>{(reduce ? value : animated).toFixed(decimals)}{suffix}</span>
}

function Stat({ label, value, decimals = 0, suffix, hint, children }) {
  return (
    <Card>
      <p className="text-sm font-medium text-slate-700">{label}</p>
      <p className="mt-1 text-3xl font-bold tracking-tight text-slate-900">{value == null ? '–' : <CountUp value={value} decimals={decimals} suffix={suffix} />}</p>
      {children}
      {hint && <p className="mt-1 text-xs text-slate-600">{hint}</p>}
    </Card>
  )
}

export default function DashboardPage() {
  const { user } = useAuth()
  const { data, loading, error, reload } = useLoad(() => api.get('/dashboard/').then((r) => r.data))
  if (loading && !data) return <Loading label="Crunching your progress…" />
  if (error && !data) return <ErrorBanner onRetry={reload}>{error}</ErrorBanner>
  const d = data

  if (!d.has_data) {
    return (
      <>
        <PageHeader title={`Welcome, ${user.first_name || 'student'}`} subtitle="Your progress dashboard fills up as you study." />
        <EmptyState title="Nothing to show yet" action={<Link to="/setup" className="inline-flex min-h-10 items-center rounded-lg bg-brand-600 px-4 text-sm font-semibold text-white">Set up your syllabus</Link>}>
          Add your subjects, topics and exam dates, generate a plan, then complete sessions and take quizzes to see real progress here.
        </EmptyState>
      </>
    )
  }

  const weekly = d.weekly_hours.map((w) => ({ ...w, label: fmtDay(w.week_start, { day: 'numeric', month: 'short' }) }))
  const trend = d.quiz_trend.map((t, i) => ({ ...t, n: i + 1, label: fmtDay(t.date, { day: 'numeric', month: 'short' }) }))
  const mastery = d.mastery.filter((m) => m.mastery != null)
  const untested = d.mastery.length - mastery.length

  return (
    <>
      <PageHeader title={`Hello, ${user.first_name || user.email}`} subtitle={`Your progress as of ${fmtDay(d.today, { weekday: 'long', day: 'numeric', month: 'long' })}.`}
        actions={<Link to="/planner" className="inline-flex min-h-10 items-center rounded-lg bg-brand-600 px-4 text-sm font-semibold text-white hover:bg-brand-700">Open planner</Link>} />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Reveal><Stat label="Syllabus completed" value={d.completion_percent} decimals={1} suffix="%" hint={`${fmtMinutes(d.covered_minutes)} of ${fmtMinutes(d.total_estimated_minutes)} studied`}><div className="mt-2"><ProgressBar value={d.completion_percent} label="Syllabus completed" /></div></Stat></Reveal>
        <Reveal delay={0.05}><Stat label="Current streak" value={d.streak_days} suffix={d.streak_days === 1 ? ' day' : ' days'} hint={d.streak_days ? 'Consecutive days with a completed session' : 'Complete a session today to start a streak'} /></Reveal>
        <Reveal delay={0.1}><Stat label="Study time completed" value={d.total_completed_hours} decimals={1} suffix=" h" hint={`Today: ${d.today_tasks.completed}/${d.today_tasks.total} tasks done`} /></Reveal>
        <Reveal delay={0.15}><Stat label="Average quiz score" value={d.average_quiz_score} decimals={0} suffix="%" hint={d.average_quiz_score == null ? 'No quizzes taken yet' : `${d.quiz_trend.length} recent attempt${d.quiz_trend.length === 1 ? '' : 's'}`} /></Reveal>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Reveal><Card aria-labelledby="weekly-title">
          <h2 id="weekly-title" className="mb-1 text-base font-semibold text-slate-900">Completed study hours by week</h2>
          <p className="mb-3 text-xs text-slate-600">Weeks start on Monday; counts completed sessions in your timezone.</p>
          {d.total_completed_hours === 0 ? <p className="rounded-lg bg-slate-50 p-6 text-center text-sm text-slate-700">No completed sessions yet. Finish a task in the planner to see your hours here.</p> : (
            <div role="img" aria-label={`Bar chart of completed study hours per week. ${weekly.map((w) => `${w.label}: ${w.hours} hours`).join('; ')}`} className="h-64">
              <ResponsiveContainer width="100%" height="100%"><BarChart data={weekly} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="label" tick={AXIS} tickLine={false} interval={0} /><YAxis tick={AXIS} tickLine={false} allowDecimals={false} unit="h" />
                <Tooltip formatter={(v) => [`${v} h`, 'Completed']} labelFormatter={(l) => `Week of ${l}`} cursor={{ fill: '#eef2ff' }} /><Bar dataKey="hours" fill={BRAND} radius={[4, 4, 0, 0]} />
              </BarChart></ResponsiveContainer>
            </div>)}
        </Card></Reveal>

        <Reveal delay={0.05}><Card aria-labelledby="trend-title">
          <h2 id="trend-title" className="mb-1 text-base font-semibold text-slate-900">Quiz score trend</h2>
          <p className="mb-3 text-xs text-slate-600">Your last 20 attempts. Scores under the dashed line (60%) trigger re-planning.</p>
          {trend.length === 0 ? <p className="rounded-lg bg-slate-50 p-6 text-center text-sm text-slate-700">No quiz attempts yet. <Link to="/quizzes" className="font-semibold text-brand-700 underline">Take a quiz</Link> to start the trend.</p> : (
            <div role="img" aria-label={`Line chart of quiz scores: ${trend.map((t) => `${t.topic} ${Math.round(t.score)}%`).join(', ')}`} className="h-64">
              <ResponsiveContainer width="100%" height="100%"><LineChart data={trend} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="n" tick={AXIS} tickLine={false} allowDecimals={false} label={{ value: 'Attempt #', position: 'insideBottom', offset: -2, fontSize: 12, fill: '#475569' }} height={36} /><YAxis domain={[0, 100]} tick={AXIS} tickLine={false} unit="%" />
                <ReferenceLine y={60} stroke="#be123c" strokeDasharray="5 4" />
                <Tooltip formatter={(v, _n, p) => [`${v}%`, `${p.payload.topic} (${p.payload.label})`]} labelFormatter={(n) => `Attempt ${n}`} /><Line type="monotone" dataKey="score" stroke={BRAND} strokeWidth={2.5} dot={{ r: 4, fill: BRAND }} activeDot={{ r: 6 }} />
              </LineChart></ResponsiveContainer>
            </div>)}
        </Card></Reveal>

        <Reveal><Card aria-labelledby="mastery-title" className="lg:col-span-2">
          <h2 id="mastery-title" className="mb-1 text-base font-semibold text-slate-900">Topic mastery</h2>
          <p className="mb-3 text-xs text-slate-600">Weighted average of your quiz scores per topic (weakest first).{untested > 0 && ` ${untested} topic${untested === 1 ? ' has' : 's have'} not been quizzed yet.`}</p>
          {mastery.length === 0 ? <p className="rounded-lg bg-slate-50 p-6 text-center text-sm text-slate-700">Mastery appears after your first quiz on a topic.</p> : (
            <div role="img" aria-label={`Bar chart of topic mastery: ${mastery.map((m) => `${m.topic} ${Math.round(m.mastery)}%`).join(', ')}`} style={{ height: Math.max(180, mastery.length * 38 + 30) }}>
              <ResponsiveContainer width="100%" height="100%"><BarChart data={mastery} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 0 }}>
                <CartesianGrid stroke={GRID} horizontal={false} /><XAxis type="number" domain={[0, 100]} tick={AXIS} unit="%" /><YAxis type="category" dataKey="topic" width={150} tick={AXIS} tickLine={false} />
                <ReferenceLine x={60} stroke="#be123c" strokeDasharray="5 4" />
                <Tooltip formatter={(v) => [`${Math.round(v)}%`, 'Mastery']} cursor={{ fill: '#f1f5f9' }} />
                <Bar dataKey="mastery" radius={[0, 4, 4, 0]}>{mastery.map((m) => <Cell key={m.topic_id} fill={m.color} />)}</Bar>
              </BarChart></ResponsiveContainer>
            </div>)}
        </Card></Reveal>

        <Reveal><Card className="lg:col-span-2">
          <h2 className="mb-3 text-base font-semibold text-slate-900">Upcoming exams</h2>
          {d.upcoming_exams.length === 0 ? <p className="text-sm text-slate-700">No upcoming exams. Add exam dates in setup.</p> : (
            <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{d.upcoming_exams.map((e) => (
              <li key={e.subject} className="min-w-0 rounded-lg border border-slate-200 p-3"><p className="flex min-w-0 items-center gap-2 break-words text-sm font-semibold text-slate-900"><span aria-hidden="true" className="h-3 w-3 shrink-0 rounded-full" style={{ background: e.color }} /><span className="min-w-0">{e.subject}</span></p>
                <p className="mt-1 text-sm text-slate-700">{fmtDay(e.date, { weekday: 'short', day: 'numeric', month: 'short' })}</p><div className="mt-1"><Badge tone={e.days_remaining <= 7 ? 'red' : e.days_remaining <= 21 ? 'amber' : 'indigo'}>{countdownLabel(e.days_remaining)}</Badge></div></li>))}</ul>)}
        </Card></Reveal>
      </div>
    </>
  )
}
