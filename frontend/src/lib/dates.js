export const pad = (n) => String(n).padStart(2, '0')
/** yyyy-mm-dd for a Date, using its *local* calendar fields (never UTC). */
export const toISO = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
export const fromISO = (s) => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d) }
export const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x }
export const startOfWeek = (d) => addDays(d, -((d.getDay() + 6) % 7)) // Monday
export const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
export const fmtDay = (iso, opts = { weekday: 'short', day: 'numeric', month: 'short' }) => fromISO(iso).toLocaleDateString(undefined, opts)
export const fmtMinutes = (m) => { const h = Math.floor(m / 60), r = m % 60; return h ? (r ? `${h}h ${r}m` : `${h}h`) : `${r}m` }
export const countdownLabel = (days) => days < 0 ? `${-days} days ago` : days === 0 ? 'Today' : days === 1 ? 'Tomorrow' : `In ${days} days`
/** Today's local date as yyyy-mm-dd (browser calendar). */
export const todayISO = () => toISO(new Date())
