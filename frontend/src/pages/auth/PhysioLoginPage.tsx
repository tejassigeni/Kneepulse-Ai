import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext'
import { ApiError, authApi } from '../../lib/api'

export function PhysioLoginPage() {
  const { user, loading, login, sessionNotice, clearNotice } = useAuth()
  const navigate = useNavigate()

  const [forgotMode, setForgotMode] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [infoMessage, setInfoMessage] = useState<string | null>(null)

  if (!loading && user) {
    return <Navigate to={user.role === 'physiotherapist' ? '/physio' : '/patient'} replace />
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setInfoMessage(null)
    clearNotice()
    setSubmitting(true)

    try {
      const cleanEmail = email.trim()
      if (!forgotMode) {
        await login(cleanEmail, password, 'physiotherapist')
        navigate('/physio', { replace: true })
      } else {
        const res = await authApi.forgotPassword({ email: cleanEmail, role: 'physiotherapist' })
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
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-teal-700 text-xl font-bold text-white shadow-sm">
            K
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight text-slate-900">
            KneePulse <span className="text-teal-700">Clinician Portal</span>
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Authorized physiotherapist access for caseload analytics, exercise plans, and AI alerts
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-4 flex items-center justify-between border-b border-slate-100 pb-3">
            <h2 className="text-base font-semibold text-slate-900">
              {forgotMode ? 'Clinician Password Recovery' : 'Physiotherapist Sign In'}
            </h2>
            {forgotMode && (
              <button
                type="button"
                onClick={() => {
                  setForgotMode(false)
                  setError(null)
                  setInfoMessage(null)
                }}
                className="text-xs font-medium text-teal-700 hover:underline"
              >
                Back to Sign In
              </button>
            )}
          </div>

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
            <div>
              <label htmlFor="physio-email" className="block text-xs font-medium text-slate-700">
                Professional Email
              </label>
              <input
                id="physio-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="clinician@clinic.org"
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-900 focus:border-teal-600 focus:outline-none"
              />
            </div>

            {!forgotMode && (
              <div>
                <div className="flex items-center justify-between">
                  <label
                    htmlFor="physio-password"
                    className="block text-xs font-medium text-slate-700"
                  >
                    Password
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setForgotMode(true)
                      setError(null)
                      setInfoMessage(null)
                    }}
                    className="text-xs font-medium text-teal-700 hover:underline"
                  >
                    Forgot password?
                  </button>
                </div>
                <div className="relative mt-1">
                  <input
                    id="physio-password"
                    type={showPassword ? 'text' : 'password'}
                    required
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 px-3 py-2 pr-14 text-sm text-slate-900 focus:border-teal-600 focus:outline-none"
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
                  Case-sensitive; ensure no extra spaces when pasting.
                </p>
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white shadow-2xs hover:bg-teal-800 disabled:opacity-50"
            >
              {submitting
                ? 'Authenticating…'
                : forgotMode
                  ? 'Submit Recovery Request'
                  : 'Sign In to Clinician Portal'}
            </button>
          </form>

          <div className="mt-4 rounded-xl bg-slate-50 px-3.5 py-2.5 text-[11px] text-slate-600">
            Physiotherapist accounts are clinic-provisioned by administrators. Public
            self-registration is disabled for clinical roles.
          </div>

          <div className="mt-4 border-t border-slate-100 pt-4 text-center text-xs text-slate-500">
            Looking for patient exercises?{' '}
            <Link to="/patient/login" className="font-semibold text-brand-600 hover:underline">
              Patient Login →
            </Link>
          </div>
        </div>

        <p className="text-center text-[11px] text-slate-400">
          KneePulse AI · RBAC Enforced · Simulated Software Environment
        </p>
      </div>
    </div>
  )
}
