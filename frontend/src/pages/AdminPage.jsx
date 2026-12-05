import { useState } from 'react'
import Modal, { ConfirmModal } from '../components/Modal'
import { Badge, Button, Card, EmptyState, ErrorBanner, Field, inputClass, Loading, Notice, PageHeader, cx } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import api, { errorMessage, fetchAll, fieldErrors } from '../lib/api'
import { useLoad } from '../lib/hooks'

const TABS = [['users', 'Users'], ['templates', 'Subject templates'], ['quizzes', 'Quizzes & questions']]

export default function AdminPage() {
  const [tab, setTab] = useState('users')
  return (
    <>
      <PageHeader title="Administration" subtitle="Manage users, syllabus templates and the shared quiz question bank." />
      <div role="tablist" aria-label="Admin sections" className="mb-5 flex gap-1 overflow-x-auto border-b border-slate-200">
        {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cx('whitespace-nowrap border-b-2 px-4 py-2.5 text-sm font-semibold', tab === k ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-600 hover:text-slate-900')}>{l}</button>)}
      </div>
      {tab === 'users' && <UsersPanel />}
      {tab === 'templates' && <TemplatesPanel />}
      {tab === 'quizzes' && <QuizzesPanel />}
    </>
  )
}

/* ------------------------------------------------------------------ users */
function UsersPanel() {
  const { user: me } = useAuth()
  const [search, setSearch] = useState('')
  const { data, loading, error, reload } = useLoad(() => fetchAll('/admin/users/', search ? { search } : {}), [search])
  const [msg, setMsg] = useState(null)
  const patch = async (u, body) => {
    setMsg(null)
    try { await api.patch(`/admin/users/${u.id}/`, body); setMsg({ tone: 'success', text: `Updated ${u.email}.` }); reload(true) }
    catch (e) { setMsg({ tone: 'warn', text: errorMessage(e) }) }
  }
  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <Field label="Search by email" id="usearch"><input id="usearch" className={cx(inputClass, 'w-64')} value={search} onChange={(e) => setSearch(e.target.value)} placeholder="name@example.com" /></Field>
      </div>
      <ErrorBanner onRetry={reload}>{error}</ErrorBanner>
      {msg && <div className="mb-3" aria-live="polite"><Notice tone={msg.tone}>{msg.text}</Notice></div>}
      {loading && !data ? <Loading /> : data?.length === 0 ? <EmptyState title="No users match" /> : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] text-sm">
            <thead><tr className="text-left text-xs uppercase tracking-wide text-slate-600"><th className="py-2 pr-3">User</th><th className="px-2">Role</th><th className="px-2">Status</th><th className="px-2">Joined</th></tr></thead>
            <tbody>{data?.map((u) => (
              <tr key={u.id} className="border-t border-slate-100">
                <td className="py-2 pr-3 font-medium text-slate-900">{u.email}{u.id === me.id && <span className="ml-2 text-xs text-slate-600">(you)</span>}<div className="text-xs font-normal text-slate-600">{u.first_name} {u.last_name}</div></td>
                <td className="px-2"><label className="sr-only" htmlFor={`role-${u.id}`}>Role for {u.email}</label>
                  <select id={`role-${u.id}`} className={cx(inputClass, 'w-32')} value={u.role} onChange={(e) => patch(u, { role: e.target.value })}><option value="student">Student</option><option value="admin">Admin</option></select></td>
                <td className="px-2"><Button variant={u.is_active ? 'secondary' : 'primary'} onClick={() => patch(u, { is_active: !u.is_active })} aria-label={`${u.is_active ? 'Deactivate' : 'Activate'} ${u.email}`}>{u.is_active ? 'Deactivate' : 'Activate'}</Button> <Badge tone={u.is_active ? 'green' : 'red'}>{u.is_active ? 'Active' : 'Inactive'}</Badge></td>
                <td className="px-2 text-slate-700">{new Date(u.date_joined).toLocaleDateString()}</td>
              </tr>))}</tbody>
          </table>
        </div>)}
    </Card>
  )
}

/* -------------------------------------------------------------- templates */
const blankTopic = () => ({ name: '', difficulty: 3, estimated_minutes: 60, notes: '' })

function TemplatesPanel() {
  const { data, loading, error, reload } = useLoad(() => fetchAll('/admin/templates/'))
  const [edit, setEdit] = useState(null)
  const [del, setDel] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const remove = async () => { setBusy(true); try { await api.delete(`/admin/templates/${del.id}/`); setDel(null); reload(true) } catch (e) { setErr(errorMessage(e)); setDel(null) } finally { setBusy(false) } }
  return (
    <div className="space-y-4">
      <Button onClick={() => setEdit({ name: '', description: '', color: '#0ea5e9', is_active: true, topics: [blankTopic()] })}>+ New template</Button>
      <ErrorBanner onRetry={reload}>{error || err}</ErrorBanner>
      {loading && !data ? <Loading /> : data?.length === 0 ? <EmptyState title="No templates yet">Create a template students can import as a ready-made subject.</EmptyState> : (
        <div className="grid gap-4 md:grid-cols-2">{data?.map((t) => (
          <Card key={t.id}>
            <div className="flex items-start justify-between gap-2"><div><h3 className="flex items-center gap-2 font-semibold text-slate-900"><span aria-hidden="true" className="h-3 w-3 rounded-full" style={{ background: t.color }} />{t.name}</h3><p className="text-xs text-slate-600">{t.topics.length} topics · {t.is_active ? 'visible to students' : 'hidden'}</p></div>
              <div className="flex gap-1"><Button variant="secondary" onClick={() => setEdit({ ...t, topics: t.topics.map((x) => ({ ...x })) })} aria-label={`Edit template ${t.name}`}>Edit</Button><Button variant="ghost" onClick={() => setDel(t)} aria-label={`Delete template ${t.name}`}>Delete</Button></div></div>
            <ul className="mt-2 text-sm text-slate-800">{t.topics.slice(0, 4).map((x) => <li key={x.id}>• {x.name} <span className="text-slate-600">({x.estimated_minutes}m, d{x.difficulty})</span></li>)}{t.topics.length > 4 && <li className="text-slate-600">+ {t.topics.length - 4} more</li>}</ul>
          </Card>))}</div>)}
      <TemplateModal tpl={edit} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); reload(true) }} />
      <ConfirmModal open={!!del} title="Delete template?" message={`"${del?.name}" will no longer be importable. Subjects students already imported are not affected.`} onClose={() => setDel(null)} onConfirm={remove} busy={busy} />
    </div>
  )
}

function TemplateModal({ tpl, onClose, onSaved }) {
  const [form, setForm] = useState(null)
  const [key, setKey] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const k = tpl ? (tpl.id ?? 'new') : null
  if (k !== key) { setKey(k); setForm(tpl ? { ...tpl } : null); setError('') }
  const setTopic = (i, patch) => setForm({ ...form, topics: form.topics.map((t, j) => (j === i ? { ...t, ...patch } : t)) })
  const save = async () => {
    setBusy(true); setError('')
    const body = { name: form.name, description: form.description, color: form.color, is_active: form.is_active,
      topics: form.topics.filter((t) => t.name.trim()).map((t, i) => ({ name: t.name.trim(), difficulty: Number(t.difficulty), estimated_minutes: Number(t.estimated_minutes), notes: t.notes || '', position: i })) }
    try { if (tpl.id) await api.put(`/admin/templates/${tpl.id}/`, body); else await api.post('/admin/templates/', body); onSaved() }
    catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  return (
    <Modal open={!!tpl && !!form} title={tpl?.id ? 'Edit template' : 'New template'} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save} loading={busy}>Save template</Button></>}>
      {form && <div className="space-y-4">
        <ErrorBanner>{error}</ErrorBanner>
        <Field label="Template name" id="tn"><input id="tn" className={inputClass} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
        <Field label="Description" id="td"><input id="td" className={inputClass} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
        <div className="flex items-center gap-4"><label className="text-sm text-slate-800">Colour <input type="color" className="ml-1 h-8 w-12 align-middle" value={form.color} onChange={(e) => setForm({ ...form, color: e.target.value })} /></label>
          <label className="flex items-center gap-2 text-sm text-slate-800"><input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} /> Visible to students</label></div>
        <fieldset className="space-y-2"><legend className="text-sm font-semibold text-slate-900">Topics</legend>
          {form.topics.map((t, i) => (
            <div key={i} className="grid grid-cols-[1fr_4.5rem_5rem_auto] items-end gap-2">
              <input aria-label={`Topic ${i + 1} name`} placeholder="Topic name" className={inputClass} value={t.name} onChange={(e) => setTopic(i, { name: e.target.value })} />
              <input aria-label={`Topic ${i + 1} difficulty`} type="number" min="1" max="5" className={inputClass} value={t.difficulty} onChange={(e) => setTopic(i, { difficulty: e.target.value })} />
              <input aria-label={`Topic ${i + 1} minutes`} type="number" min="5" step="5" className={inputClass} value={t.estimated_minutes} onChange={(e) => setTopic(i, { estimated_minutes: e.target.value })} />
              <button type="button" aria-label={`Remove topic ${i + 1}`} className="grid h-10 w-9 place-items-center rounded-lg text-rose-700 hover:bg-rose-50" onClick={() => setForm({ ...form, topics: form.topics.filter((_, j) => j !== i) })}>✕</button>
            </div>))}
          <p className="text-xs text-slate-600">Columns: name · difficulty 1–5 · minutes</p>
          <Button variant="secondary" onClick={() => setForm({ ...form, topics: [...form.topics, blankTopic()] })}>+ Add topic</Button></fieldset>
      </div>}
    </Modal>
  )
}

/* ---------------------------------------------------------------- quizzes */
function QuizzesPanel() {
  const quizzes = useLoad(() => fetchAll('/admin/quizzes/'))
  const [selected, setSelected] = useState(null)
  const [quizModal, setQuizModal] = useState(null)
  const [err, setErr] = useState('')
  const [del, setDel] = useState(null)
  const [busy, setBusy] = useState(false)
  const removeQuiz = async () => { setBusy(true); try { await api.delete(`/admin/quizzes/${del.id}/`); if (selected?.id === del.id) setSelected(null); setDel(null); quizzes.reload(true) } catch (e) { setErr(errorMessage(e)); setDel(null) } finally { setBusy(false) } }
  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,22rem)_1fr]">
      <Card>
        <div className="mb-3 flex items-center justify-between"><h2 className="font-semibold text-slate-900">Question-bank quizzes</h2><Button onClick={() => setQuizModal({ title: '', topic_key: '', is_active: true })}>+ New</Button></div>
        <ErrorBanner onRetry={quizzes.reload}>{quizzes.error || err}</ErrorBanner>
        {quizzes.loading && !quizzes.data ? <Loading /> : quizzes.data?.length === 0 ? <p className="text-sm text-slate-700">No quizzes yet. Create one for a topic name such as “Binary trees”.</p> : (
          <ul className="space-y-2">{quizzes.data?.map((q) => (
            <li key={q.id}><div className={cx('flex items-center gap-2 rounded-lg border p-2', selected?.id === q.id ? 'border-brand-600 bg-brand-50' : 'border-slate-200')}>
              <button className="min-w-0 flex-1 text-left" onClick={() => setSelected(q)} aria-pressed={selected?.id === q.id}><span className="block truncate text-sm font-semibold text-slate-900">{q.title}</span><span className="block text-xs text-slate-700">topic “{q.topic_key}” · {q.question_count} questions{!q.is_active && ' · inactive'}</span></button>
              <button aria-label={`Edit quiz ${q.title}`} className="rounded px-2 py-1 text-xs font-semibold text-brand-700 hover:bg-brand-50" onClick={() => setQuizModal(q)}>Edit</button>
              <button aria-label={`Delete quiz ${q.title}`} className="rounded px-2 py-1 text-xs font-semibold text-rose-700 hover:bg-rose-50" onClick={() => setDel(q)}>Delete</button></div></li>))}</ul>)}
      </Card>
      {selected ? <QuestionsPanel quiz={selected} onChanged={() => quizzes.reload(true)} /> : <EmptyState title="Select a quiz">Choose a quiz on the left to add or edit its multiple-choice questions.</EmptyState>}
      <QuizModal quiz={quizModal} onClose={() => setQuizModal(null)} onSaved={(q) => { setQuizModal(null); setSelected(q); quizzes.reload(true) }} />
      <ConfirmModal open={!!del} title="Delete quiz?" message={`"${del?.title}" and all its questions will be deleted. Students' past attempts are kept.`} onClose={() => setDel(null)} onConfirm={removeQuiz} busy={busy} />
    </div>
  )
}

function QuizModal({ quiz, onClose, onSaved }) {
  const [form, setForm] = useState(null)
  const [key, setKey] = useState(null)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const k = quiz ? (quiz.id ?? 'new') : null
  if (k !== key) { setKey(k); setForm(quiz ? { title: quiz.title, topic_key: quiz.topic_key, is_active: quiz.is_active } : null); setErrors({}) }
  const save = async () => {
    setBusy(true); setErrors({})
    try { const { data } = quiz.id ? await api.patch(`/admin/quizzes/${quiz.id}/`, form) : await api.post('/admin/quizzes/', form); onSaved(data) }
    catch (e) { setErrors({ ...fieldErrors(e), _: errorMessage(e) }) } finally { setBusy(false) }
  }
  return (
    <Modal open={!!quiz && !!form} title={quiz?.id ? 'Edit quiz' : 'New quiz'} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save} loading={busy}>Save quiz</Button></>}>
      {form && <div className="space-y-4">
        {errors._ && !errors.title && !errors.topic_key && <ErrorBanner>{errors._}</ErrorBanner>}
        <Field label="Title" id="qt" error={errors.title}><input id="qt" className={inputClass} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field>
        <Field label="Topic name this quiz covers" id="qk" error={errors.topic_key} hint="Matches a student's topic with the same name (case-insensitive)."><input id="qk" className={inputClass} value={form.topic_key} onChange={(e) => setForm({ ...form, topic_key: e.target.value })} /></Field>
        <label className="flex items-center gap-2 text-sm text-slate-800"><input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} /> Active</label>
      </div>}
    </Modal>
  )
}

function QuestionsPanel({ quiz, onChanged }) {
  const { data, loading, error, reload } = useLoad(() => fetchAll('/admin/questions/', { quiz: quiz.id }), [quiz.id])
  const [edit, setEdit] = useState(null)
  const [del, setDel] = useState(null)
  const [busy, setBusy] = useState(false)
  const remove = async () => { setBusy(true); try { await api.delete(`/admin/questions/${del.id}/`); setDel(null); reload(true); onChanged() } finally { setBusy(false) } }
  return (
    <Card>
      <div className="mb-3 flex items-center justify-between"><h2 className="font-semibold text-slate-900">{quiz.title}: questions</h2><Button onClick={() => setEdit({ quiz: quiz.id, text: '', choices: ['', '', '', ''], correct_index: 0, explanation: '' })}>+ Add question</Button></div>
      <ErrorBanner onRetry={reload}>{error}</ErrorBanner>
      {loading && !data ? <Loading /> : data?.length === 0 ? <p className="text-sm text-slate-700">This quiz has no questions yet, so students cannot take it.</p> : (
        <ol data-lenis-prevent className="max-h-[32rem] space-y-3 overflow-y-auto overscroll-contain pr-1">{data?.map((q, i) => (
          <li key={q.id} className="rounded-lg border border-slate-200 p-3">
            <p className="text-sm font-semibold text-slate-900">{i + 1}. {q.text}</p>
            <ul className="mt-1 text-sm">{q.choices.map((c, ci) => <li key={ci} className={ci === q.correct_index ? 'font-semibold text-emerald-800' : 'text-slate-800'}>{ci === q.correct_index ? '✔ ' : '○ '}{c}</li>)}</ul>
            <div className="mt-2 flex gap-2"><Button variant="secondary" onClick={() => setEdit(q)} aria-label={`Edit question ${i + 1}`}>Edit</Button><Button variant="ghost" onClick={() => setDel(q)} aria-label={`Delete question ${i + 1}`}>Delete</Button></div>
          </li>))}</ol>)}
      <QuestionModal q={edit} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); reload(true); onChanged() }} />
      <ConfirmModal open={!!del} title="Delete question?" message="This question will be removed from the quiz." onClose={() => setDel(null)} onConfirm={remove} busy={busy} />
    </Card>
  )
}

function QuestionModal({ q, onClose, onSaved }) {
  const [form, setForm] = useState(null)
  const [key, setKey] = useState(null)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const k = q ? (q.id ?? `new-${q.quiz}`) : null
  if (k !== key) { setKey(k); setForm(q ? { ...q, choices: [...q.choices] } : null); setErrors({}) }
  const save = async () => {
    setBusy(true); setErrors({})
    const body = { quiz: form.quiz, text: form.text, choices: form.choices.map((c) => c.trim()).filter(Boolean), correct_index: form.correct_index, explanation: form.explanation }
    try { if (q.id) await api.patch(`/admin/questions/${q.id}/`, body); else await api.post('/admin/questions/', body); onSaved() }
    catch (e) { setErrors({ ...fieldErrors(e), _: errorMessage(e) }) } finally { setBusy(false) }
  }
  const setChoice = (i, v) => setForm({ ...form, choices: form.choices.map((c, j) => (j === i ? v : c)) })
  return (
    <Modal open={!!q && !!form} title={q?.id ? 'Edit question' : 'New question'} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save} loading={busy}>Save question</Button></>}>
      {form && <div className="space-y-4">
        {errors._ && <ErrorBanner>{errors._}</ErrorBanner>}
        <Field label="Question" id="qq" error={errors.text}><textarea id="qq" rows={2} className={inputClass} value={form.text} onChange={(e) => setForm({ ...form, text: e.target.value })} /></Field>
        <fieldset className="space-y-2"><legend className="text-sm font-medium text-slate-800">Choices (select the correct one)</legend>
          {form.choices.map((c, i) => (
            <div key={i} className="flex items-center gap-2">
              <input type="radio" name="correct" aria-label={`Choice ${i + 1} is correct`} checked={form.correct_index === i} onChange={() => setForm({ ...form, correct_index: i })} className="h-4 w-4" />
              <input aria-label={`Choice ${i + 1}`} className={inputClass} value={c} onChange={(e) => setChoice(i, e.target.value)} placeholder={`Choice ${i + 1}`} />
            </div>))}
          {(errors.choices || errors.correct_index) && <p role="alert" className="text-xs font-medium text-rose-700">{errors.choices || errors.correct_index}</p>}
        </fieldset>
        <Field label="Explanation (shown after submitting)" id="qe"><input id="qe" className={inputClass} value={form.explanation} onChange={(e) => setForm({ ...form, explanation: e.target.value })} /></Field>
      </div>}
    </Modal>
  )
}
