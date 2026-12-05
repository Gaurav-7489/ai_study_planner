import data from './demoData.json'

/**
 * Read-only demo preview. Serves a snapshot of the seeded demo student's data (taken from the real API)
 * through an axios adapter, so the app can be explored without a backend or an account. Dates are shifted
 * so the snapshot's "today" is the visitor's today. Every write is refused.
 */
const FLAG = 'asp.demo'
export const isDemo = () => sessionStorage.getItem(FLAG) === '1'
export const setDemo = (on) => (on ? sessionStorage.setItem(FLAG, '1') : sessionStorage.removeItem(FLAG))
export const demoUser = data.user

const DAY = 86400000
const utcDay = (iso) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10))
const localToday = () => { const d = new Date(); return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) }
const shiftDays = () => Math.round((localToday() - utcDay(data.today.date)) / DAY)
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/

function shift(value, days) {
  if (typeof value === 'string' && ISO_DATE.test(value)) return new Date(utcDay(value) + days * DAY).toISOString().slice(0, 10)
  if (Array.isArray(value)) return value.map((v) => shift(v, days))
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, k === 'weekday' ? v : shift(v, days)]))
  return value
}

const page = (results) => ({ count: results.length, next: null, previous: null, results })

function route(url, params = {}) {
  const path = url.replace(/^\/+/, '').replace(/\/+$/, '')
  const d = shift(data, shiftDays())
  switch (path) {
    case 'auth/profile': return d.user
    case 'dashboard': return d.dashboard
    case 'plan/today': return d.today
    case 'plan/summary': return d.summary
    case 'sessions': return page(d.sessions.filter((s) => (!params.date_from || s.date >= params.date_from) && (!params.date_to || s.date <= params.date_to)))
    case 'subjects': case 'availability': case 'mastery': case 'attempts': case 'templates': case 'exams':
      return page(d[path])
    case 'blocked-dates': return page(d.blocked)
    default: return undefined
  }
}

const refuse = (config, status, detail) => Promise.reject(Object.assign(new Error(detail), {
  config, response: { status, data: { detail }, headers: {}, config },
}))

export function demoAdapter(config) {
  if ((config.method || 'get').toLowerCase() !== 'get') {
    return refuse(config, 403, 'This is a read-only demo preview. Create an account to save changes.')
  }
  const body = route(config.url || '', config.params || {})
  if (body === undefined) return refuse(config, 404, 'Not available in the demo preview.')
  return Promise.resolve({ data: body, status: 200, statusText: 'OK', headers: {}, config, request: {} })
}
