import { useCallback, useEffect, useRef, useState } from 'react'
import { errorMessage } from './api'

/** Load data on mount / when deps change. Returns { data, loading, error, reload, setData }. */
export function useLoad(fn, deps = []) {
  const [state, setState] = useState({ data: null, loading: true, error: '' })
  const fnRef = useRef(fn)
  fnRef.current = fn
  const run = useCallback(async (silent = false) => {
    if (!silent) setState((s) => ({ ...s, loading: true, error: '' }))
    try { setState({ data: await fnRef.current(), loading: false, error: '' }) }
    catch (err) { setState((s) => ({ ...s, loading: false, error: errorMessage(err) })) }
  }, [])
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { run() }, deps)
  return { ...state, reload: run, setData: (data) => setState((s) => ({ ...s, data })) }
}
