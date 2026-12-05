import { useState } from 'react'
import { Button, Card, ErrorBanner, Field, inputClass, Notice, PageHeader } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { errorMessage, fieldErrors } from '../lib/api'

export default function ProfilePage() {
  const { user, updateProfile } = useAuth()
  const [form, setForm] = useState({ first_name: user.first_name, last_name: user.last_name, email: user.email, timezone: user.timezone, reminders_enabled: user.reminders_enabled })
  const [errors, setErrors] = useState({})
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => { setSaved(false); setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }) }

  const submit = async (e) => {
    e.preventDefault(); setError(''); setErrors({}); setBusy(true)
    try { await updateProfile(form); setSaved(true) }
    catch (err) { setErrors(fieldErrors(err)); setError(errorMessage(err)) }
    finally { setBusy(false) }
  }

  return (
    <>
      <PageHeader title="Profile" subtitle="Your timezone decides when each study day starts and when sessions count as missed." />
      <Card className="max-w-xl">
        <form onSubmit={submit} className="space-y-4" noValidate>
          <ErrorBanner>{error}</ErrorBanner>
          {saved && <Notice tone="success">Profile saved.</Notice>}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="First name" id="fn" error={errors.first_name}><input id="fn" className={inputClass} value={form.first_name} onChange={set('first_name')} /></Field>
            <Field label="Last name" id="ln" error={errors.last_name}><input id="ln" className={inputClass} value={form.last_name} onChange={set('last_name')} /></Field>
          </div>
          <Field label="Email" id="em" error={errors.email}><input id="em" type="email" className={inputClass} value={form.email} onChange={set('email')} /></Field>
          <Field label="Timezone (IANA name)" id="tz" error={errors.timezone} hint="Example: Asia/Kolkata, Europe/London, America/New_York"><input id="tz" className={inputClass} value={form.timezone} onChange={set('timezone')} /></Field>
          <label className="flex items-center gap-2 text-sm text-slate-800"><input type="checkbox" className="h-4 w-4" checked={form.reminders_enabled} onChange={set('reminders_enabled')} /> Email me my tasks each day</label>
          <p className="text-xs text-slate-600">Role: <strong>{user.role}</strong> (only an administrator can change this)</p>
          <Button type="submit" loading={busy}>Save changes</Button>
        </form>
      </Card>
    </>
  )
}
