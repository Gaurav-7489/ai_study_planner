import axios from 'axios'
import { demoAdapter, isDemo, setDemo } from './demo'

const STORAGE_KEY = 'asp.auth'
export const API_BASE = import.meta.env.VITE_API_URL || '/api'

export const tokenStore = {
  get() { try { return JSON.parse(localStorage.getItem(STORAGE_KEY)) } catch { return null } },
  set(tokens) { localStorage.setItem(STORAGE_KEY, JSON.stringify(tokens)) },
  clear() { localStorage.removeItem(STORAGE_KEY) },
}

const api = axios.create({ baseURL: API_BASE, headers: { 'Content-Type': 'application/json' } })

api.interceptors.request.use((config) => {
  const tokens = tokenStore.get()
  if (tokens?.access && !config.skipAuth) config.headers.Authorization = `Bearer ${tokens.access}`
  return config
})

const realAdapter = api.defaults.adapter
if (isDemo()) api.defaults.adapter = demoAdapter
/** Switch the whole app between the real API and the read-only demo preview. */
export function setDemoMode(on) { setDemo(on); api.defaults.adapter = on ? demoAdapter : realAdapter }

let refreshing = null
async function refreshAccess() {
  const tokens = tokenStore.get()
  if (!tokens?.refresh) throw new Error('no refresh token')
  refreshing ??= axios.post(`${API_BASE}/auth/refresh/`, { refresh: tokens.refresh })
    .then(({ data }) => { tokenStore.set({ ...tokens, access: data.access, refresh: data.refresh || tokens.refresh }); return data.access })
    .finally(() => { refreshing = null })
  return refreshing
}

api.interceptors.response.use(
  (r) => r,
  async (error) => {
    const original = error.config
    if (error.response?.status === 401 && original && !original._retry && !original.skipAuth && tokenStore.get()?.refresh) {
      original._retry = true
      try {
        const access = await refreshAccess()
        original.headers.Authorization = `Bearer ${access}`
        return api(original)
      } catch {
        tokenStore.clear()
        window.dispatchEvent(new Event('asp:logout'))
      }
    }
    return Promise.reject(error)
  },
)

/** Turn any axios/DRF error into a message a student can act on. */
export function errorMessage(err, fallback = 'Something went wrong. Please try again.') {
  if (!err?.response) return err?.code === 'ERR_NETWORK' ? 'Cannot reach the server. Check that the backend is running.' : fallback
  const data = err.response.data
  if (data?.detail) return data.detail
  if (typeof data === 'string') return fallback
  return fallback
}

/** Field-level errors from the API: { field: "message" }. */
export function fieldErrors(err) {
  const errors = err?.response?.data?.errors
  if (!errors) return {}
  return Object.fromEntries(Object.entries(errors).map(([k, v]) => [k, Array.isArray(v) ? v.join(' ') : typeof v === 'object' ? JSON.stringify(v) : String(v)]))
}

/** Fetch every page of a paginated endpoint. */
export async function fetchAll(url, params = {}) {
  const out = []
  let page = 1
  for (;;) {
    const { data } = await api.get(url, { params: { ...params, page, page_size: 200 } })
    out.push(...data.results)
    if (!data.next) return out
    page += 1
  }
}

export default api
