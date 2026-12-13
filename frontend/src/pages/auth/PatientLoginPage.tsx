import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext'
import { ApiError, authApi } from '../../lib/api'

type AuthMode = 'login' | 'register' | 'forgot'

export function PatientLoginPage() {
  const { user, loading, login, registerPatient, sessionNotice, clearNotice } = useAuth()
  const navigate = useNavigate()

  const [mode, setMode] = useState<AuthMode>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [confirmPassword, setConfirmPassword] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [infoMessage, setInfoMessage] = useState<string | null>(null)

  if (!loading && user) {
    return <Navigate to={user.role === 'physiotherapist' ? '/physio' : '/patient'} replace />
  }

  function switchMode(next: AuthMode) {
    setMode(next)
    setError(null)
    setInfoMessage(null)
    clearNotice()
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setInfoMessage(null)
    clearNotice()
    setSubmitting(true)

    try {
      const cleanEmail = email.trim()
      if (mode === 'login') {
        await login(cleanEmail, password, 'patient')
        navigate('/patient', { replace: true })
      } else if (mode === 'register') {
        if (password !== confirmPassword) {
          setError('Passwords do not match.')
          return
        }
        await registerPatient(cleanEmail, password, displayName.trim())
        navigate('/patient', { replace: true })
      } else {
        const res = await authApi.forgotPassword({ email: cleanEmail, role: 'patient' })
        setInfoMessage(
          res.development_note ? `${res.message} ${res.development_note}` : res.message,
        )
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message)
      } else if (err instanceof Error) {
        setError(err.message)
      } else {
        setError('Unable to complete request.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="flex min-h-screen flex-col justify-center bg-slate-50 px-4 py-10">
      <div className="mx-auto w-full max-w-md space-y-6">
        <div className="text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-600 text-xl font-bold text-white shadow-sm">
            K
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight text-slate-900">
            KneePulse <span className="text-brand-600">Patient Portal</span>
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Track assigned knee mobility exercises, live movement telemetry, and session progress
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          {mode !== 'forgot' ? (
            <div className="mb-5 grid grid-cols-2 gap-1 rounded-xl bg-slate-100 p-1">
              <button
                type="button"
                onClick={() => switchMode('login')}
                className={`rounded-lg py-2 text-sm font-semibold transition ${
                  mode === 'login'
                    ? 'bg-white text-slate-900 shadow-2xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => switchMode('register')}
                className={`rounded-lg py-2 text-sm font-semibold transition ${
                  mode === 'register'
                    ? 'bg-white text-slate-900 shadow-2xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Create Account
              </button>
            </div>
          ) : (
            <div className="mb-5 flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-base font-semibold text-slate-900">Reset Patient Password</h2>
              <button
                type="button"
                onClick={() => switchMode('login')}
                className="text-xs font-medium text-brand-600 hover:underline"
              >
                Back to Sign In
              </button>
            </div>
          )}

          {sessionNotice && (
            <div
              role="alert"
              className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-800"
            >
              {sessionNotice}
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700"
            >
              {error}
            </div>
          )}

          {infoMessage && (
            <div
              role="status"
              className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-800"
            >
              {infoMessage}
            </div>
          )}

          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
            {mode === 'register' && (
              <div>
                <label htmlFor="patient-name" className="block text-xs font-medium text-slate-700">
                  Full Name
                </label>
                <input
                  id="patient-name"
                  type="text"
                  required
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="e.g. Alice Walker"
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:outline-none"
                />
              </div>
            )}

            <div>
              <label htmlFor="patient-email" className="block text-xs font-medium text-slate-700">
                Email Address
              </label>
              <input
                id="patient-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:outline-none"
              />
            </div>

            {mode !== 'forgot' && (
              <div>
                <div className="flex items-center justify-between">
                  <label
                    htmlFor="patient-password"
                    className="block text-xs font-medium text-slate-700"
                  >
                    Password
                  </label>
                  {mode === 'login' && (
                    <button
                      type="button"
                      onClick={() => switchMode('forgot')}
                      className="text-xs font-medium text-brand-600 hover:underline"
                    >
                      Forgot password?
                    </button>
                  )}
                </div>
                <div className="relative mt-1">
                  <input
                    id="patient-password"
                    type={showPassword ? 'text' : 'password'}
                    required
                    minLength={mode === 'register' ? 8 : 1}
                    autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 px-3 py-2 pr-14 text-sm text-slate-900 focus:border-brand-500 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="absolute inset-y-0 right-2 flex items-center text-xs font-medium text-slate-500 hover:text-slate-800"
                  >
                    {showPassword ? 'Hide' : 'Show'}
                  </button>
                </div>
                <p className="mt-1 text-[11px] text-slate-500">
                  {mode === 'register'
                    ? 'Minimum 8 characters with at least one letter and one number.'
                    : 'Case-sensitive; ensure no extra spaces when pasting.'}
                </p>
              </div>
            )}

            {mode === 'register' && (
              <div>
                <label
                  htmlFor="patient-confirm-password"
                  className="block text-xs font-medium text-slate-700"
                >
                  Confirm Password
                </label>
                <input
                  id="patient-confirm-password"
                  type="password"
                  required
                  minLength={8}
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:outline-none"
                />
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-2xs hover:bg-brand-700 disabled:opacity-50"
            >
              {submitting
                ? 'Please wait…'
                : mode === 'login'
                  ? 'Sign In to Patient Portal'
                  : mode === 'register'
                    ? 'Create Patient Account'
                    : 'Request Password Reset'}
            </button>
          </form>

          <div className="mt-5 border-t border-slate-100 pt-4 text-center text-xs text-slate-500">
            Are you a rehabilitation clinician?{' '}
            <Link
              to="/physiotherapist/login"
              className="font-semibold text-teal-700 hover:underline"
            >
              Physiotherapist Login →
            </Link>
          </div>
        </div>

        <p className="text-center text-[11px] text-slate-400">
          KneePulse AI · Simulated Software Environment · Not a Medical Device
        </p>
      </div>
    </div>
  )
}
