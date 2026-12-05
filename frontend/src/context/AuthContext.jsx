import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import api, { tokenStore, setDemoMode } from '../lib/api'
import { demoUser, isDemo } from '../lib/demo'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(isDemo() ? demoUser : null)
  const [loading, setLoading] = useState(Boolean(tokenStore.get()) && !isDemo())

  const clear = useCallback(() => { tokenStore.clear(); setDemoMode(false); setUser(null) }, [])

  useEffect(() => {
    const onForcedLogout = () => setUser(null)
    window.addEventListener('asp:logout', onForcedLogout)
    return () => window.removeEventListener('asp:logout', onForcedLogout)
  }, [])

  useEffect(() => {
    if (!tokenStore.get() || isDemo()) return
    api.get('/auth/profile/').then(({ data }) => setUser(data)).catch(() => clear()).finally(() => setLoading(false))
  }, [clear])

  const accept = ({ access, refresh, user: u }) => { tokenStore.set({ access, refresh }); setUser(u); return u }

  const value = useMemo(() => ({
    user, loading, isAdmin: user?.role === 'admin',
    login: async (email, password) => accept((await api.post('/auth/login/', { email, password }, { skipAuth: true })).data),
    register: async (payload) => accept((await api.post('/auth/register/', payload, { skipAuth: true })).data),
    startDemo: () => { tokenStore.clear(); setDemoMode(true); setUser(demoUser) },
    updateProfile: async (payload) => { const { data } = await api.patch('/auth/profile/', payload); setUser(data); return data },
    logout: async () => {
      const tokens = tokenStore.get()
      try { if (tokens?.refresh) await api.post('/auth/logout/', { refresh: tokens.refresh }) } catch { /* token already invalid: still sign out locally */ }
      clear()
    },
  }), [user, loading, clear])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export const useAuth = () => useContext(AuthContext)
