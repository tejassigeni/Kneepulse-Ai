import type { ReactNode } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { useSystemStatus } from '../../hooks/useSystemStatus'
import type { Physiotherapist } from '../../lib/api'

interface PhysioLayoutProps {
  physiotherapists: Physiotherapist[]
  selectedPhysioId: string | null
  onSelectPhysio: (id: string) => void
  signedInName?: string | null
  onLogout?: () => void
  tokenIssued: boolean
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
      ? 'bg-teal-50 text-teal-800'
      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
  }`

export function PhysioLayout({
  physiotherapists,
  selectedPhysioId,
  onSelectPhysio,
  signedInName,
  onLogout,
  tokenIssued,
  onRefresh,
  loading,
  error,
  actionMessage,
  onClearMessages,
  children,
}: PhysioLayoutProps) {
  const { health, readiness } = useSystemStatus()
  const systemHealthy = Boolean(health && readiness?.database.ok)

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-3.5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-700 font-bold text-white shadow-xs">
              K
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-lg font-semibold tracking-tight">
                  KneePulse <span className="text-teal-700">Clinician</span>
                </span>
                <span className="rounded-full bg-teal-100 px-2.5 py-0.5 text-[11px] font-semibold text-teal-800">
                  Physiotherapist Portal
                </span>
              </div>
              <p className="text-xs text-slate-500">
                Caseload Analytics, Session Comparisons &amp; Anomaly Review
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {physiotherapists.length > 1 ? (
              <div className="flex items-center gap-2">
                <label htmlFor="physio-selector" className="text-xs font-medium text-slate-500">
                  Clinician
                </label>
                <select
                  id="physio-selector"
                  value={selectedPhysioId ?? ''}
                  onChange={(e) => onSelectPhysio(e.target.value)}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 shadow-2xs focus:border-teal-600 focus:outline-none"
                >
                  {physiotherapists.map((pt) => (
                    <option key={pt.id} value={pt.id}>
                      {pt.display_name}
                      {pt.reference_code ? ` (${pt.reference_code})` : ''}
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <div className="rounded-lg border border-teal-200 bg-teal-50/60 px-3 py-1.5 text-xs font-medium text-teal-900">
                Clinician: <span className="font-semibold">{signedInName ?? physiotherapists[0]?.display_name ?? 'Physiotherapist'}</span>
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
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
                tokenIssued
                  ? 'border-teal-200 bg-teal-50 text-teal-800'
                  : 'border-slate-200 bg-slate-50 text-slate-600'
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  tokenIssued && systemHealthy ? 'bg-emerald-500' : 'bg-amber-400'
                }`}
                aria-hidden
              />
              {tokenIssued ? 'RBAC: Physiotherapist' : 'Connecting…'}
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
          aria-label="Physiotherapist navigation"
          className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 border-t border-slate-100 px-6 py-2"
        >
          <div className="flex flex-wrap items-center gap-1">
            <NavLink to="/physio" end className={navLinkClass}>
              Caseload Overview
            </NavLink>
            <NavLink to="/physio/patient" className={navLinkClass}>
              Patient Workspace
            </NavLink>
          </div>
          <Link
            to="/patient/login"
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900"
          >
            Patient Login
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
