import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import {
  authApi,
  setAuthToken,
  setUnauthorizedHandler,
  type AuthUser,
  type Role,
} from '../lib/api'

const STORAGE_KEY = 'kneepulse_auth_token'

function readStoredToken(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}

function writeStoredToken(token: string | null): void {
  try {
    if (token) {
      window.localStorage.setItem(STORAGE_KEY, token)
    } else {
      window.localStorage.removeItem(STORAGE_KEY)
    }
  } catch {
    // Ignore storage quota / test-sandbox errors cleanly.
  }
}

export interface AuthContextValue {
  user: AuthUser | null
  token: string | null
  loading: boolean
  sessionNotice: string | null
  login: (
    email: string,
    password: string,
    expectedRole: 'patient' | 'physiotherapist',
  ) => Promise<AuthUser>
  registerPatient: (email: string, password: string, displayName: string) => Promise<AuthUser>
  logout: () => Promise<void>
  clearNotice: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setTokenState] = useState<string | null>(() => {
    const initial = readStoredToken()
    setAuthToken(initial)
    return initial
  })
  const [user, setUser] = useState<AuthUser | null>(null)
  const [loading, setLoading] = useState<boolean>(() => Boolean(readStoredToken()))
  const [sessionNotice, setSessionNotice] = useState<string | null>(null)

  const handleExpiredSession = useCallback(() => {
    setAuthToken(null)
    writeStoredToken(null)
    setTokenState(null)
    setUser(null)
    setSessionNotice('Your session expired or was signed out. Please log in again.')
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(handleExpiredSession)
    return () => setUnauthorizedHandler(null)
  }, [handleExpiredSession])

  useEffect(() => {
    const current = readStoredToken()
    if (!current) return
    let cancelled = false
    setAuthToken(current)
    authApi
      .me()
      .then((me) => {
        if (cancelled) return
        setUser({
          user_id: me.user_id ?? null,
          email: me.email ?? null,
          role: me.role,
          actor_id: me.actor_id,
          display_name: me.display_name ?? me.subject,
        })
      })
      .catch(() => {
        if (cancelled) return
        setAuthToken(null)
        writeStoredToken(null)
        setTokenState(null)
        setUser(null)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  const login = useCallback(
    async (
      email: string,
      password: string,
      expectedRole: 'patient' | 'physiotherapist',
    ): Promise<AuthUser> => {
      const res = await authApi.login({ email, password, expected_role: expectedRole })
      setAuthToken(res.access_token)
      writeStoredToken(res.access_token)
      setTokenState(res.access_token)
      setUser(res.user)
      setSessionNotice(null)
      return res.user
    },
    [],
  )

  const registerPatient = useCallback(
    async (email: string, password: string, displayName: string): Promise<AuthUser> => {
      const res = await authApi.registerPatient({
        email,
        password,
        display_name: displayName,
      })
      setAuthToken(res.access_token)
      writeStoredToken(res.access_token)
      setTokenState(res.access_token)
      setUser(res.user)
      setSessionNotice(null)
      return res.user
    },
    [],
  )

  const logout = useCallback(async () => {
    try {
      if (token) {
        await authApi.logout()
      }
    } catch {
      // Clear local session regardless of server/network response during sign-out.
    } finally {
      setAuthToken(null)
      writeStoredToken(null)
      setTokenState(null)
      setUser(null)
    }
  }, [token])

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        loading,
        sessionNotice,
        login,
        registerPatient,
        logout,
        clearNotice: () => setSessionNotice(null),
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside <AuthProvider>')
  }
  return ctx
}

export function ProtectedRoute({
  allowedRole,
  children,
}: {
  allowedRole: Extract<Role, 'patient' | 'physiotherapist'>
  children: ReactNode
}) {
  const { user, loading } = useAuth()
  const location = useLocation()

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="rounded-xl border border-slate-200 bg-white px-6 py-4 text-sm text-slate-600 shadow-xs">
          Verifying session…
        </div>
      </div>
    )
  }

  if (!user) {
    const loginPath = allowedRole === 'physiotherapist' ? '/physiotherapist/login' : '/patient/login'
    return <Navigate to={loginPath} state={{ from: location.pathname }} replace />
  }

  if (user.role !== allowedRole && user.role !== 'admin') {
    const redirectPath = user.role === 'physiotherapist' ? '/physio' : '/patient'
    return <Navigate to={redirectPath} replace />
  }

  return <>{children}</>
}
