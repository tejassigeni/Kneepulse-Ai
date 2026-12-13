import type { ReactNode } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { useSystemStatus } from '../hooks/useSystemStatus'
import type { Patient } from '../lib/api'

interface AppLayoutProps {
  patients: Patient[]
  selectedPatientId: string | null
  onSelectPatient: (id: string) => void
  signedInName?: string | null
  onLogout?: () => void
  onRefresh: () => void
  loading: boolean
  error: string | null
  actionMessage: string | null
  onClearMessages: () => void
  children: ReactNode
}

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3.5 py-2 text-sm font-medium transition ${
    isActive
      ? 'bg-brand-50 text-brand-700'
      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
  }`

export function AppLayout({
  patients,
  selectedPatientId,
  onSelectPatient,
  signedInName,
  onLogout,
  onRefresh,
  loading,
  error,
  actionMessage,
  onClearMessages,
  children,
}: AppLayoutProps) {
  const { health, readiness } = useSystemStatus()
  const systemHealthy = Boolean(health && readiness?.database.ok)

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-3.5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 font-bold text-white shadow-xs">
              K
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-lg font-semibold tracking-tight">
                  KneePulse <span className="text-brand-600">AI</span>
                </span>
                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                  Patient Portal
                </span>
              </div>
              <p className="text-xs text-slate-500">Dual-IMU Knee Rehabilitation Monitoring</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {patients.length > 1 ? (
              <div className="flex items-center gap-2">
                <label htmlFor="patient-selector" className="text-xs font-medium text-slate-500">
                  Active Patient
                </label>
                <select
                  id="patient-selector"
                  value={selectedPatientId ?? ''}
                  onChange={(e) => onSelectPatient(e.target.value)}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 shadow-2xs focus:border-brand-500 focus:outline-none"
                >
                  {patients.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.display_name} ({p.patient_code})
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700">
                Signed in: <span className="font-semibold text-slate-900">{signedInName ?? patients[0]?.display_name ?? 'Patient'}</span>
              </div>
            )}

            <button
              type="button"
              onClick={onRefresh}
              disabled={loading}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {loading ? 'Syncing…' : 'Refresh'}
            </button>

            <span
              title={systemHealthy ? 'API and PostgreSQL ready' : 'Checking backend status'}
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-600"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  systemHealthy ? 'bg-emerald-500' : 'bg-amber-400'
                }`}
                aria-hidden
              />
              {systemHealthy ? 'API Connected' : 'API Check'}
            </span>

            <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-medium text-amber-800">
              Research / Simulated Build · Not for Clinical Use
            </span>

            {onLogout && (
              <button
                type="button"
                onClick={onLogout}
                className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Sign Out
              </button>
            )}
          </div>
        </div>

        <nav
          aria-label="Patient navigation"
          className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 border-t border-slate-100 px-6 py-2"
        >
          <div className="flex flex-wrap items-center gap-1">
            <NavLink to="/patient" end className={navLinkClass}>
              Overview
            </NavLink>
            <NavLink to="/patient/live" className={navLinkClass}>
              Live Exercise Session
            </NavLink>
            <NavLink to="/patient/performance" className={navLinkClass}>
              My Performance
            </NavLink>
            <NavLink to="/patient/sessions" className={navLinkClass}>
              Sessions &amp; Reports
            </NavLink>
            <NavLink to="/patient/profile" className={navLinkClass}>
              Profile &amp; System
            </NavLink>
          </div>
          <Link
            to="/physiotherapist/login"
            className="rounded-lg border border-teal-200 bg-teal-50 px-3 py-1.5 text-xs font-semibold text-teal-800 hover:bg-teal-100"
          >
            Clinician Login
          </Link>
        </nav>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-6">
        {error && (
          <div
            role="alert"
            className="no-print mb-5 flex items-center justify-between rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            <span>{error}</span>
            <button
              type="button"
              onClick={onClearMessages}
              className="ml-4 text-xs font-semibold text-rose-700 hover:underline"
            >
              Dismiss
            </button>
          </div>
        )}

        {actionMessage && (
          <div
            role="status"
            className="no-print mb-5 flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
          >
            <span>{actionMessage}</span>
            <button
              type="button"
              onClick={onClearMessages}
              className="ml-4 text-xs font-semibold text-emerald-700 hover:underline"
            >
              Dismiss
            </button>
          </div>
        )}

        {children}
      </main>
    </div>
  )
}
