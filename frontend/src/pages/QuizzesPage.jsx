import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Reveal } from '../components/MotionKit'
import { Badge, Button, Card, EmptyState, ErrorBanner, Loading, Notice, PageHeader, ProgressBar, cx } from '../components/ui'
import api, { errorMessage, fetchAll } from '../lib/api'
import { useLoad } from '../lib/hooks'

const FALLBACK = {
  no_key: 'AI is not configured, so offline syllabus-based questions were used.',
  timeout: 'The AI service timed out, so offline questions were used.',
  provider_error: 'The AI service was unavailable, so offline questions were used.',
  invalid_output: 'The AI answer could not be validated, so offline questions were used.',
}
const fmtDate = (s) => new Date(s).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

export default function QuizzesPage() {
  const [tab, setTab] = useState('topics')
  const [active, setActive] = useState(null) // { topic, quiz, generation }
  const [result, setResult] = useState(null)

  if (active) return <TakeQuiz {...active} onCancel={() => setActive(null)} onDone={(r) => { setActive(null); setResult(r) }} />
  if (result) return <Result result={result} onClose={() => setResult(null)} />
  return (
    <>
      <PageHeader title="Quizzes" subtitle="Test yourself by topic. A score below 60% boosts the topic and re-plans your remaining timetable." />
      <div role="tablist" className="mb-5 flex gap-1 border-b border-slate-200">
        {[['topics', 'Take a quiz'], ['history', 'Attempt history']].map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cx('border-b-2 px-4 py-2.5 text-sm font-semibold', tab === k ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-600 hover:text-slate-900')}>{l}</button>
        ))}
      </div>
      {tab === 'topics' ? <TopicList onStart={setActive} /> : <History onOpen={(a) => setResult({ attempt: a, review: true })} />}
    </>
  )
}

function TopicList({ onStart }) {
  const subjects = useLoad(() => fetchAll('/subjects/'))
  const mastery = useLoad(() => fetchAll('/mastery/'))
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [tip, setTip] = useState({})
  const mByTopic = Object.fromEntries((mastery.data || []).map((m) => [m.topic, m]))

  const start = async (topic, source) => {
    setBusy(`${source}-${topic.id}`); setError('')
    try { const { data } = await api.post(`/topics/${topic.id}/quiz/`, { source }); onStart({ topic, quiz: data.quiz, generation: data.generation }) }
    catch (e) { setError(errorMessage(e)) } finally { setBusy('') }
  }
  const getTip = async (topic) => {
    setBusy(`tip-${topic.id}`)
    try { const { data } = await api.get(`/topics/${topic.id}/tip/`); setTip((t) => ({ ...t, [topic.id]: data })) } catch (e) { setError(errorMessage(e)) } finally { setBusy('') }
  }

  if (subjects.loading && !subjects.data) return <Loading />
  const list = (subjects.data || []).filter((s) => s.topics.length)
  if (!list.length) return <EmptyState title="No topics to quiz yet" action={<Link to="/setup" className="inline-flex min-h-10 items-center rounded-lg bg-brand-600 px-4 text-sm font-semibold text-white">Add your syllabus</Link>}>Add subjects and topics first, then come back to test yourself.</EmptyState>
  return (
    <div className="space-y-5">
      <ErrorBanner onRetry={subjects.reload}>{error || subjects.error}</ErrorBanner>
      {list.map((s, i) => (
        <Reveal key={s.id} delay={i * 0.04}>
          <Card>
            <h2 className="mb-3 flex items-center gap-2 text-base font-semibold text-slate-900"><span aria-hidden="true" className="h-3 w-3 rounded-full" style={{ background: s.color }} />{s.name}</h2>
            <ul className="divide-y divide-slate-100">
              {s.topics.map((t) => {
                const m = mByTopic[t.id]
                return (
                  <li key={t.id} className="py-3">
                    <div className="flex flex-wrap items-center gap-3">
                      <div className="min-w-0 flex-1">
                        <p className="font-medium text-slate-900">{t.name}</p>
                        <p className="text-xs text-slate-700">{m ? <>Mastery {Math.round(m.mastery)}% · {m.attempts} attempt{m.attempts === 1 ? '' : 's'}{m.priority_boost > 0 && <> · <Badge tone="amber">priority +{m.priority_boost}</Badge></>}</> : 'Not attempted yet'}</p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <Button loading={busy === `auto-${t.id}`} onClick={() => start(t, 'auto')} aria-label={`Take quiz on ${t.name}`}>Take quiz</Button>
                        <Button variant="secondary" loading={busy === `ai-${t.id}`} onClick={() => start(t, 'ai')} aria-label={`Generate AI quiz on ${t.name}`}>AI quiz</Button>
                        <Button variant="ghost" loading={busy === `tip-${t.id}`} onClick={() => getTip(t)} aria-label={`Study tip for ${t.name}`}>Tip</Button>
                      </div>
                    </div>
                    {tip[t.id] && <p className="mt-2 rounded-lg bg-indigo-50 px-3 py-2 text-sm text-indigo-950">💡 {tip[t.id].tip} <span className="text-xs text-indigo-800">({tip[t.id].source === 'ai' ? 'AI tip' : 'offline tip'})</span></p>}
                  </li>
                )
              })}
            </ul>
          </Card>
        </Reveal>
      ))}
    </div>
  )
}

function TakeQuiz({ topic, quiz, generation, onCancel, onDone }) {
  const [answers, setAnswers] = useState({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const answered = Object.keys(answers).length
  const submit = async () => {
    setBusy(true); setError('')
    try {
      const payload = quiz.questions.map((q) => ({ question: q.id, selected: answers[q.id] ?? null }))
      const { data } = await api.post(`/quizzes/${quiz.id}/submit/`, { topic: topic.id, answers: payload })
      onDone(data)
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  return (
    <>
      <PageHeader title={quiz.title} subtitle={`${topic.name} · ${quiz.questions.length} questions`} actions={<Button variant="secondary" onClick={onCancel}>Leave quiz</Button>} />
      {generation?.fallback_reason && <div className="mb-4"><Notice tone="info">{FALLBACK[generation.fallback_reason]}</Notice></div>}
      {generation?.source === 'ai' && <div className="mb-4"><Notice tone="info">These questions were generated by AI and validated before use.</Notice></div>}
      <div className="mb-4"><ProgressBar value={(answered / quiz.questions.length) * 100} label="Questions answered" /><p className="mt-1 text-xs text-slate-700">{answered} of {quiz.questions.length} answered</p></div>
      <ol className="space-y-4">
        {quiz.questions.map((q, i) => (
          <li key={q.id}>
            <Card>
              <fieldset>
                <legend className="mb-3 text-base font-semibold text-slate-900">{i + 1}. {q.text}</legend>
                <div className="space-y-2">
                  {q.choices.map((c, ci) => (
                    <label key={ci} className={cx('flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border px-3 py-2 text-sm', answers[q.id] === ci ? 'border-brand-600 bg-brand-50 text-slate-900' : 'border-slate-200 text-slate-800 hover:bg-slate-50')}>
                      <input type="radio" name={`q-${q.id}`} className="h-4 w-4" checked={answers[q.id] === ci} onChange={() => setAnswers({ ...answers, [q.id]: ci })} />{c}
                    </label>
                  ))}
                </div>
              </fieldset>
            </Card>
          </li>
        ))}
      </ol>
      <div className="mt-5 space-y-3"><ErrorBanner>{error}</ErrorBanner>
        {answered < quiz.questions.length && <p className="text-sm text-amber-900">Unanswered questions count as wrong.</p>}
        <Button onClick={submit} loading={busy}>Submit answers</Button></div>
    </>
  )
}

function Result({ result, onClose }) {
  const a = result.attempt
  const adapt = result.adaptation
  const pct = Number(a.score_percent)
  return (
    <>
      <PageHeader title="Quiz result" subtitle={`${a.topic_name} · ${a.quiz_title}`} actions={<Button onClick={onClose}>Back to quizzes</Button>} />
      <Card className="mb-4">
        <div className="flex flex-wrap items-center gap-6">
          <div><p className={cx('text-5xl font-bold', pct < 60 ? 'text-rose-700' : 'text-emerald-700')}>{Math.round(pct)}%</p><p className="text-sm text-slate-700">{a.correct_count} of {a.total_questions} correct</p></div>
          <div className="min-w-48 flex-1"><ProgressBar value={pct} color={pct < 60 ? '#e11d48' : '#059669'} label="Score" /></div>
        </div>
        {adapt && <div className="mt-4"><Notice tone={adapt.low_score ? 'warn' : 'success'} title={adapt.low_score ? 'Your plan has been adapted' : 'On track'}>{adapt.message}{adapt.plan && ` (${adapt.plan.sessions_created} sessions added, ${adapt.plan.sessions_removed} replaced.)`} {adapt.low_score && <Link className="font-semibold underline" to="/planner">See your timetable</Link>}</Notice></div>}
        {result.mastery && <p className="mt-3 text-sm text-slate-700">Topic mastery is now <strong>{Math.round(result.mastery.mastery)}%</strong>{result.mastery.priority_boost > 0 && <> and priority boost is <strong>+{result.mastery.priority_boost}</strong></>}.</p>}
      </Card>
      <ol className="space-y-3">
        {a.answers.map((x, i) => (
          <li key={i}><Card className={x.is_correct ? 'border-emerald-200' : 'border-rose-200'}>
            <p className="font-semibold text-slate-900">{i + 1}. {x.question_text} <Badge tone={x.is_correct ? 'green' : 'red'}>{x.is_correct ? 'Correct' : 'Wrong'}</Badge></p>
            <ul className="mt-2 space-y-1 text-sm">{x.choices.map((c, ci) => (
              <li key={ci} className={cx('rounded px-2 py-1', ci === x.correct_index ? 'bg-emerald-50 font-semibold text-emerald-900' : ci === x.selected_index ? 'bg-rose-50 text-rose-900 line-through' : 'text-slate-800')}>
                {ci === x.correct_index ? '✔ ' : ci === x.selected_index ? '✘ ' : ''}{c}{ci === x.selected_index && ' (your answer)'}
              </li>))}</ul>
            {x.selected_index == null && <p className="mt-1 text-xs text-slate-700">You did not answer this question.</p>}
            {x.explanation && <p className="mt-2 text-sm text-slate-700">💡 {x.explanation}</p>}
          </Card></li>
        ))}
      </ol>
    </>
  )
}

function History({ onOpen }) {
  const { data, loading, error, reload } = useLoad(() => fetchAll('/attempts/'))
  const [busy, setBusy] = useState(null)
  const [err, setErr] = useState('')
  if (loading && !data) return <Loading />
  const open = async (a) => { setBusy(a.id); try { const { data: full } = await api.get(`/attempts/${a.id}/`); onOpen(full) } catch (e) { setErr(errorMessage(e)) } finally { setBusy(null) } }
  if (data?.length === 0) return <EmptyState title="No attempts yet">Take a quiz and your results will appear here.</EmptyState>
  return (
    <Card>
      <ErrorBanner onRetry={reload}>{error || err}</ErrorBanner>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[480px] text-sm">
          <thead><tr className="text-left text-xs uppercase tracking-wide text-slate-600"><th className="py-2 pr-3">When</th><th className="px-2">Topic</th><th className="px-2">Score</th><th /></tr></thead>
          <tbody>{data?.map((a) => (
            <tr key={a.id} className="border-t border-slate-100"><td className="py-2 pr-3 text-slate-800">{fmtDate(a.submitted_at)}</td><td className="px-2 font-medium text-slate-900">{a.topic_name}<span className="block text-xs font-normal text-slate-600">{a.subject_name}</span></td>
              <td className="px-2"><Badge tone={a.low_score ? 'red' : 'green'}>{Math.round(a.score_percent)}% ({a.correct_count}/{a.total_questions})</Badge></td>
              <td className="text-right"><Button variant="ghost" loading={busy === a.id} onClick={() => open(a)}>Review</Button></td></tr>))}</tbody>
        </table>
      </div>
    </Card>
  )
}
