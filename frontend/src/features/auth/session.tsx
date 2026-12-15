import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { isUnauthorized, observeSession, refreshSession } from '../../api/client'
import type { User } from '../../types/auth'

const SessionContext = createContext<{
  user: User | null
  loading: boolean
  connectionError: boolean
  retry: () => void
} | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const [connectionError, setConnectionError] = useState(false)

  function retry() {
    setLoading(true)
    setConnectionError(false)
    void refreshSession().catch((error: unknown) => {
      if (!isUnauthorized(error)) setConnectionError(true)
    }).finally(() => setLoading(false))
  }

  useEffect(() => {
    const unsubscribe = observeSession(setUser)
    retry()
    return unsubscribe
  }, [])

  return <SessionContext.Provider value={{ user, loading, connectionError, retry }}>{children}</SessionContext.Provider>
}

export function useSession() {
  const context = useContext(SessionContext)
  if (!context) throw new Error('SessionProvider is required.')
  return context
}
