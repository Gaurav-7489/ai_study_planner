import { useState } from 'react'
import { Link } from 'react-router-dom'
import Modal, { ConfirmModal } from '../components/Modal'
import MonthCalendar from '../components/MonthCalendar'
import { Reveal } from '../components/MotionKit'
import { Badge, Button, Card, EmptyState, ErrorBanner, Field, inputClass, Loading, Notice, PageHeader, ProgressBar } from '../components/ui'
import { cx } from '../components/ui'
import api, { errorMessage, fetchAll, fieldErrors } from '../lib/api'
import { countdownLabel, fmtDay, fmtMinutes, todayISO, WEEKDAYS } from '../lib/dates'
import { useLoad } from '../lib/hooks'

const TABS = [['subjects', 'Subjects & topics'], ['availability', 'Weekly availability'], ['blocked', 'Blocked dates']]
const PALETTE = ['#4f46e5', '#0ea5e9', '#059669', '#d97706', '#db2777', '#7c3aed', '#dc2626']

export default function SetupPage() {
  const [tab, setTab] = useState('subjects')
  const subjects = useLoad(() => fetchAll('/subjects/'))
  const availability = useLoad(() => fetchAll('/availability/'))
  const weekly = (availability.data || []).reduce((s, a) => s + a.minutes, 0)
  const list = subjects.data || []
  const checklist = [
    ['Add a subject', list.length > 0],
    ['Add topics to it', list.some((s) => s.topics.length > 0)],
    ['Set an exam date', list.some((s) => s.exam)],
    ['Set weekly study time', weekly > 0],
  ]
  const done = checklist.filter(([, ok]) => ok).length

  return (
    <>
      <PageHeader title="Syllabus & setup" subtitle="Tell the planner what you need to study, when your exams are, and how much time you have."
        actions={done === 4 && <Link to="/planner" className="inline-flex min-h-10 items-center rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700">Go to planner →</Link>} />
      <Card className="mb-6">
        <div className="mb-3 flex items-center justify-between"><h2 className="text-sm font-semibold text-slate-900">Setup progress</h2><span className="text-sm text-slate-700">{done} of 4 done</span></div>
        <ProgressBar value={(done / 4) * 100} label="Setup progress" />
        <ul className="mt-3 grid gap-1 text-sm sm:grid-cols-2 lg:grid-cols-4">
          {checklist.map(([label, ok]) => <li key={label} className={cx('flex items-center gap-2', ok ? 'text-emerald-800' : 'text-slate-700')}><span aria-hidden="true">{ok ? '✔' : '○'}</span>{label}</li>)}
        </ul>
      </Card>

      <div role="tablist" aria-label="Setup sections" className="mb-5 flex gap-1 overflow-x-auto border-b border-slate-200">
        {TABS.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={tab === key} onClick={() => setTab(key)}
            className={cx('whitespace-nowrap border-b-2 px-4 py-2.5 text-sm font-semibold', tab === key ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-600 hover:text-slate-900')}>{label}</button>
        ))}
      </div>
      {tab === 'subjects' && <SubjectsPanel state={subjects} />}
      {tab === 'availability' && <AvailabilityPanel state={availability} />}
      {tab === 'blocked' && <BlockedPanel />}
    </>
  )
}

/* ---------------------------------------------------------------- subjects */
function SubjectsPanel({ state }) {
  const { data, loading, error, reload } = state
  const [subjectModal, setSubjectModal] = useState(null) // {} new | subject edit
  const [importOpen, setImportOpen] = useState(false)
  if (loading && !data) return <Loading />
  return (
    <div className="space-y-4">
      <ErrorBanner onRetry={reload}>{error}</ErrorBanner>
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => setSubjectModal({})}>+ New subject</Button>
        <Button variant="secondary" onClick={() => setImportOpen(true)}>Import from template</Button>
      </div>
      {data?.length === 0 && <EmptyState title="No subjects yet" action={<Button onClick={() => setSubjectModal({})}>Add your first subject</Button>}>Add a subject, then list its topics with a difficulty and an estimated study time.</EmptyState>}
      {data?.map((s, i) => <Reveal key={s.id} delay={i * 0.04}><SubjectCard subject={s} onChanged={() => reload(true)} onEdit={() => setSubjectModal(s)} /></Reveal>)}
      <SubjectModal subject={subjectModal} onClose={() => setSubjectModal(null)} onSaved={() => { setSubjectModal(null); reload(true) }} />
      <ImportModal open={importOpen} onClose={() => setImportOpen(false)} onImported={() => { setImportOpen(false); reload(true) }} />
    </div>
  )
}

function SubjectCard({ subject, onChanged, onEdit }) {
  const [topicModal, setTopicModal] = useState(null)
  const [confirm, setConfirm] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const remove = async () => {
    setBusy(true)
    try { await api.delete(confirm.url); setConfirm(null); onChanged() } catch (e) { setErr(errorMessage(e)); setConfirm(null) } finally { setBusy(false) }
  }

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <span aria-hidden="true" className="h-4 w-4 rounded-full" style={{ background: subject.color }} />
          <div><h3 className="text-lg font-semibold text-slate-900">{subject.name}</h3><p className="text-xs text-slate-600">{subject.topics.length} topics · {fmtMinutes(subject.total_minutes)} to study</p></div>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={onEdit}>Edit</Button>
          <Button variant="ghost" aria-label={`Delete subject ${subject.name}`} onClick={() => setConfirm({ url: `/subjects/${subject.id}/`, title: 'Delete subject?', message: `"${subject.name}" and all its topics, exam date and planned sessions will be removed.` })}>Delete</Button>
        </div>
      </div>
      <ErrorBanner>{err}</ErrorBanner>
      <ExamRow subject={subject} onChanged={onChanged} />
      <div className="mt-4">
        {subject.topics.length === 0 ? <p className="rounded-lg bg-slate-50 px-3 py-3 text-sm text-slate-700">No topics yet. Add the chapters you need to cover.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[420px] text-sm">
              <thead><tr className="text-left text-xs uppercase tracking-wide text-slate-600"><th className="py-2 pr-3 font-semibold">Topic</th><th className="px-3 font-semibold">Difficulty</th><th className="px-3 font-semibold">Time</th><th /></tr></thead>
              <tbody>
                {subject.topics.map((t) => (
                  <tr key={t.id} className="border-t border-slate-100">
                    <td className="py-2 pr-3 font-medium text-slate-900">{t.name}</td>
                    <td className="px-3"><Badge tone={t.difficulty >= 4 ? 'red' : t.difficulty === 3 ? 'amber' : 'green'}>{t.difficulty}/5</Badge></td>
                    <td className="px-3 text-slate-800">{fmtMinutes(t.estimated_minutes)}</td>
                    <td className="space-x-1 whitespace-nowrap py-1 text-right">
                      <button className="rounded px-2 py-1.5 text-xs font-semibold text-brand-700 hover:bg-brand-50" aria-label={`Edit topic ${t.name}`} onClick={() => setTopicModal(t)}>Edit</button>
                      <button className="rounded px-2 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50" aria-label={`Delete topic ${t.name}`} onClick={() => setConfirm({ url: `/topics/${t.id}/`, title: 'Delete topic?', message: `"${t.name}" will be removed from the syllabus and from the timetable.` })}>Delete</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Button variant="secondary" className="mt-3" onClick={() => setTopicModal({ subject: subject.id })}>+ Add topic</Button>
      </div>
      <TopicModal topic={topicModal} subjectId={subject.id} onClose={() => setTopicModal(null)} onSaved={() => { setTopicModal(null); onChanged() }} />
      <ConfirmModal open={!!confirm} title={confirm?.title} message={confirm?.message} onClose={() => setConfirm(null)} onConfirm={remove} busy={busy} />
    </Card>
  )
}

function ExamRow({ subject, onChanged }) {
  const [date, setDate] = useState(subject.exam?.date || '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const exam = subject.exam
  const save = async () => {
    setError(''); setBusy(true)
    try {
      if (exam) await api.patch(`/exams/${exam.id}/`, { date }); else await api.post('/exams/', { subject: subject.id, date })
      onChanged()
    } catch (e) { setError(fieldErrors(e).date || fieldErrors(e).subject || errorMessage(e)) } finally { setBusy(false) }
  }
  const clear = async () => { setBusy(true); try { await api.delete(`/exams/${exam.id}/`); setDate(''); onChanged() } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) } }
  return (
    <div className="mt-4 flex flex-wrap items-end gap-3 rounded-lg bg-slate-50 p-3">
      <Field label="Exam date" id={`exam-${subject.id}`} error={error}>
        <input id={`exam-${subject.id}`} type="date" min={todayISO()} className={cx(inputClass, 'w-44')} value={date} onChange={(e) => setDate(e.target.value)} />
      </Field>
      <Button onClick={save} loading={busy} disabled={!date || date === exam?.date}>{exam ? 'Update date' : 'Set exam date'}</Button>
      {exam && <Button variant="ghost" onClick={clear} disabled={busy}>Remove</Button>}
      {exam && <div className="ml-auto text-right"><Badge tone={exam.days_remaining <= 7 ? 'red' : exam.days_remaining <= 21 ? 'amber' : 'indigo'}>{countdownLabel(exam.days_remaining)}</Badge><p className="mt-1 text-xs text-slate-600">{fmtDay(exam.date, { weekday: 'long', day: 'numeric', month: 'long' })}</p></div>}
    </div>
  )
}

function SubjectModal({ subject, onClose, onSaved }) {
  const editing = subject?.id
  const [form, setForm] = useState(null)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const [lastKey, setLastKey] = useState(null)
  const key = subject ? (subject.id ?? 'new') : null
  if (key !== lastKey) { setLastKey(key); setForm(subject ? { name: subject.name || '', color: subject.color || PALETTE[0], description: subject.description || '' } : null); setErrors({}) }
  const submit = async (e) => {
    e?.preventDefault(); setBusy(true); setErrors({})
    try { if (editing) await api.patch(`/subjects/${subject.id}/`, form); else await api.post('/subjects/', form); onSaved() }
    catch (err) { setErrors({ ...fieldErrors(err), _: errorMessage(err) }) } finally { setBusy(false) }
  }
  return (
    <Modal open={!!subject && !!form} title={editing ? 'Edit subject' : 'New subject'} onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} loading={busy}>Save subject</Button></>}>
      {form && <form onSubmit={submit} className="space-y-4" noValidate>
        {errors._ && !errors.name && <ErrorBanner>{errors._}</ErrorBanner>}
        <Field label="Subject name" id="sname" error={errors.name}><input id="sname" className={inputClass} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Data Structures" /></Field>
        <fieldset><legend className="mb-1 text-sm font-medium text-slate-800">Colour</legend>
          <div className="flex flex-wrap gap-2">{PALETTE.map((c) => <button type="button" key={c} aria-label={`Colour ${c}`} aria-pressed={form.color === c} onClick={() => setForm({ ...form, color: c })} className={cx('h-8 w-8 rounded-full border-2', form.color === c ? 'border-slate-900' : 'border-transparent')} style={{ background: c }} />)}</div>
        </fieldset>
        <Field label="Notes (optional)" id="sdesc"><textarea id="sdesc" rows={2} className={inputClass} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
        <button type="submit" className="hidden" />
      </form>}
    </Modal>
  )
}

function TopicModal({ topic, subjectId, onClose, onSaved }) {
  const editing = topic?.id
  const [form, setForm] = useState(null)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const [lastKey, setLastKey] = useState(null)
  const key = topic ? (topic.id ?? 'new') : null
  if (key !== lastKey) { setLastKey(key); setForm(topic ? { name: topic.name || '', difficulty: topic.difficulty ?? 3, estimated_minutes: topic.estimated_minutes ?? 60, notes: topic.notes || '' } : null); setErrors({}) }
  const submit = async (e) => {
    e?.preventDefault(); setBusy(true); setErrors({})
    const body = { ...form, difficulty: Number(form.difficulty), estimated_minutes: Number(form.estimated_minutes), subject: subjectId }
    try { if (editing) await api.patch(`/topics/${topic.id}/`, body); else await api.post('/topics/', body); onSaved() }
    catch (err) { setErrors({ ...fieldErrors(err), _: errorMessage(err) }) } finally { setBusy(false) }
  }
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  return (
    <Modal open={!!topic && !!form} title={editing ? 'Edit topic' : 'Add topic'} onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} loading={busy}>Save topic</Button></>}>
      {form && <form onSubmit={submit} className="space-y-4" noValidate>
        <Field label="Topic name" id="tname" error={errors.name}><input id="tname" className={inputClass} value={form.name} onChange={set('name')} placeholder="e.g. Binary trees" /></Field>
        <div className="grid grid-cols-2 gap-4">
          <Field label="Difficulty (1–5)" id="tdiff" error={errors.difficulty}><select id="tdiff" className={inputClass} value={form.difficulty} onChange={set('difficulty')}>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} – {['Very easy', 'Easy', 'Medium', 'Hard', 'Very hard'][n - 1]}</option>)}</select></Field>
          <Field label="Estimated minutes" id="tmin" error={errors.estimated_minutes} hint="5 – 6000"><input id="tmin" type="number" min="5" max="6000" step="5" className={inputClass} value={form.estimated_minutes} onChange={set('estimated_minutes')} /></Field>
        </div>
        <Field label="Syllabus notes (optional)" id="tnotes" error={errors.notes} hint="Tip: lines like “Stack: a last-in first-out structure” are used to build offline quiz questions."><textarea id="tnotes" rows={4} className={inputClass} value={form.notes} onChange={set('notes')} /></Field>
        <button type="submit" className="hidden" />
      </form>}
    </Modal>
  )
}

function ImportModal({ open, onClose, onImported }) {
  const { data, loading, error } = useLoad(() => (open ? fetchAll('/templates/') : Promise.resolve([])), [open])
  const [busy, setBusy] = useState(null)
  const [err, setErr] = useState('')
  const run = async (id) => { setBusy(id); setErr(''); try { await api.post('/subjects/import-template/', { template: id }); onImported() } catch (e) { setErr(errorMessage(e)) } finally { setBusy(null) } }
  return (
    <Modal open={open} title="Import a subject template" onClose={onClose}>
      <ErrorBanner>{error || err}</ErrorBanner>
      {loading ? <Loading /> : data?.length === 0 ? <EmptyState title="No templates yet">An administrator can publish syllabus templates here.</EmptyState> : (
        <ul className="space-y-3">{data?.map((t) => (
          <li key={t.id} className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 p-3">
            <div><p className="font-semibold text-slate-900">{t.name}</p><p className="text-xs text-slate-600">{t.topics.length} topics · {fmtMinutes(t.topics.reduce((s, x) => s + x.estimated_minutes, 0))}</p></div>
            <Button variant="secondary" loading={busy === t.id} onClick={() => run(t.id)}>Import</Button>
          </li>))}</ul>)}
    </Modal>
  )
}

/* ------------------------------------------------------------ availability */
function AvailabilityPanel({ state }) {
  const { data, loading, error, reload } = state
  const [hours, setHours] = useState(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState({ ok: false, text: '' })
  if (loading && !data) return <Loading />
  const current = hours ?? Object.fromEntries(WEEKDAYS.map((_, d) => [d, String(((data || []).find((a) => a.weekday === d)?.minutes ?? 0) / 60)]))
  const total = Object.values(current).reduce((s, v) => s + (Number(v) || 0) * 60, 0)
  const save = async () => {
    setBusy(true); setMsg({ ok: false, text: '' })
    try {
      await api.put('/availability/bulk/', WEEKDAYS.map((_, d) => ({ weekday: d, minutes: Math.round((Number(current[d]) || 0) * 60) })))
      setHours(null); await reload(true); setMsg({ ok: true, text: 'Weekly availability saved.' })
    } catch (e) { setMsg({ ok: false, text: errorMessage(e) }) } finally { setBusy(false) }
  }
  return (
    <Card>
      <h2 className="text-lg font-semibold text-slate-900">Hours you can study each weekday</h2>
      <p className="mt-1 text-sm text-slate-600">The planner never schedules more than this on a day. Use 0 for a rest day.</p>
      <ErrorBanner onRetry={reload}>{error || (!msg.ok && msg.text)}</ErrorBanner>
      {msg.ok && <div className="mt-3"><Notice tone="success">{msg.text}</Notice></div>}
      <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {WEEKDAYS.map((name, d) => (
          <Field key={name} label={name} id={`av-${d}`}>
            <div className="flex items-center gap-2"><input id={`av-${d}`} type="number" min="0" max="24" step="0.5" inputMode="decimal" className={inputClass} value={current[d]} onChange={(e) => setHours({ ...current, [d]: e.target.value })} /><span className="text-sm text-slate-700">h</span></div>
          </Field>
        ))}
      </div>
      <div className="mt-5 flex flex-wrap items-center gap-4"><Button onClick={save} loading={busy}>Save availability</Button><p className="text-sm text-slate-700">Total: <strong>{fmtMinutes(Math.round(total))}</strong> per week</p></div>
    </Card>
  )
}

/* ----------------------------------------------------------- blocked dates */
function BlockedPanel() {
  const { data, loading, error, reload } = useLoad(() => fetchAll('/blocked-dates/'))
  const [reason, setReason] = useState('')
  const [selected, setSelected] = useState(null)
  const [err, setErr] = useState('')
  const list = data || []
  const byDate = Object.fromEntries(list.map((b) => [b.date, b]))
  const toggle = async (iso) => {
    setSelected(iso); setErr('')
    try {
      if (byDate[iso]) await api.delete(`/blocked-dates/${byDate[iso].id}/`); else { await api.post('/blocked-dates/', { date: iso, reason }); setReason('') }
      await reload(true)
    } catch (e) { setErr(fieldErrors(e).date || errorMessage(e)) }
  }
  if (loading && !data) return <Loading />
  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,28rem)_1fr]">
      <Card>
        <h2 className="mb-1 text-lg font-semibold text-slate-900">Pick days you cannot study</h2>
        <p className="mb-3 text-sm text-slate-600">Click a date to block it; click a blocked date to free it again.</p>
        <Field label="Reason for the next blocked date (optional)" id="reason"><input id="reason" className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Family wedding" /></Field>
        <div className="mt-4"><MonthCalendar label="Blocked dates" marked={list.map((b) => b.date)} selected={selected} onSelect={toggle} minDate={todayISO()} /></div>
        <div className="mt-3"><ErrorBanner>{err || error}</ErrorBanner></div>
      </Card>
      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Blocked dates ({list.length})</h2>
        {list.length === 0 ? <p className="text-sm text-slate-700">No blocked dates. Every day with availability can be used.</p> : (
          <ul data-lenis-prevent className="max-h-80 divide-y divide-slate-100 overflow-y-auto overscroll-contain">
            {list.map((b) => <li key={b.id} className="flex items-center justify-between py-2 text-sm"><span><strong className="text-slate-900">{fmtDay(b.date, { weekday: 'short', day: 'numeric', month: 'long', year: 'numeric' })}</strong>{b.reason && <span className="ml-2 text-slate-600">{b.reason}</span>}</span><button className="rounded px-2 py-1 text-xs font-semibold text-rose-700 hover:bg-rose-50" onClick={() => toggle(b.date)}>Unblock</button></li>)}
          </ul>)}
      </Card>
    </div>
  )
}
