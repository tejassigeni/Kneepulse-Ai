import { useState, type FormEvent } from 'react'
import { SystemStatusCard } from '../components/SystemStatusCard'
import type { PatientDashboardState } from '../hooks/usePatientDashboard'
import { formatDateTime } from '../lib/metrics'

const FEATURE_LABELS: Record<string, string> = {
  overall_rom_deg: 'Overall ROM (deg)',
  mean_rep_rom_deg: 'Mean Rep ROM (deg)',
  max_flexion_deg: 'Max Flexion (deg)',
  min_extension_deg: 'Min Extension (deg)',
  rom_cv_pct: 'ROM CV (%)',
  mean_extension_speed_dps: 'Extension Speed (deg/s)',
  mean_flexion_speed_dps: 'Flexion Speed (deg/s)',
  mean_rep_duration_s: 'Rep Duration (s)',
  consistency_score: 'Consistency Score',
  pause_count: 'Pauses / Session',
}

export function PatientProfilePage({ state }: { state: PatientDashboardState }) {
  const { selectedPatient, careTeam, baseline, busyAction, updateDisplayName } = state
  const [editingName, setEditingName] = useState<string | null>(null)
  const displayValue = editingName ?? selectedPatient?.display_name ?? ''

  const handleSave = async (e: FormEvent) => {
    e.preventDefault()
    const trimmed = displayValue.trim()
    if (!trimmed) return
    await updateDisplayName(trimmed)
    setEditingName(null)
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Patient Profile &amp; System Health
        </h1>
        <p className="mt-0.5 text-sm text-slate-500">
          Patient metadata, assigned care team, personalised baseline summary, and backend connectivity
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
          <h2 className="text-base font-semibold text-slate-900">Patient Details</h2>
          {!selectedPatient ? (
            <p className="mt-3 text-sm text-slate-500">No patient selected.</p>
          ) : (
            <form onSubmit={(e) => void handleSave(e)} className="mt-4 space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <div className="text-xs font-medium text-slate-500">Patient Code</div>
                  <div className="mt-1 font-mono text-sm font-semibold text-slate-900">
                    {selectedPatient.patient_code}
                  </div>
                </div>
                <div>
                  <div className="text-xs font-medium text-slate-500">Registered</div>
                  <div className="mt-1 text-sm text-slate-700">
                    {formatDateTime(selectedPatient.created_at)}
                  </div>
                </div>
              </div>

              <div>
                <label
                  htmlFor="patient-display-name-input"
                  className="block text-xs font-medium text-slate-700"
                >
                  Display Name
                </label>
                <div className="mt-1 flex gap-2">
                  <input
                    id="patient-display-name-input"
                    type="text"
                    value={displayValue}
                    onChange={(e) => setEditingName(e.target.value)}
                    className="flex-1 rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={busyAction !== null || !displayValue.trim()}
                    className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                  >
                    {busyAction === 'update-profile' ? 'Saving…' : 'Save'}
                  </button>
                </div>
              </div>
            </form>
          )}
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
          <h2 className="text-base font-semibold text-slate-900">Assigned Physiotherapists</h2>
          {careTeam.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">
              No physiotherapist assigned to this patient yet.
            </p>
          ) : (
            <ul className="mt-4 divide-y divide-slate-100">
              {careTeam.map((item) => (
                <li key={item.assignment_id} className="flex items-center justify-between py-3">
                  <div>
                    <div className="font-medium text-slate-900">
                      {item.physiotherapist.display_name}
                    </div>
                    <div className="text-xs text-slate-500">
                      {item.physiotherapist.reference_code
                        ? `Ref: ${item.physiotherapist.reference_code} · `
                        : ''}
                      Assigned {formatDateTime(item.assigned_at)}
                    </div>
                  </div>
                  <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-medium text-emerald-800 capitalize">
                    {item.assignment_status}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs lg:col-span-2">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Personalised Movement Baseline
              </h2>
              <p className="text-xs text-slate-500">
                {baseline
                  ? `${baseline.baseline_version} · ${baseline.session_count} session(s) included`
                  : 'No baseline data yet'}
              </p>
            </div>
            {baseline && (
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                  baseline.is_established
                    ? 'bg-emerald-100 text-emerald-800'
                    : 'bg-amber-100 text-amber-800'
                }`}
              >
                {baseline.is_established
                  ? 'Established'
                  : `Needs ${baseline.min_sessions_required - baseline.session_count} more session(s)`}
              </span>
            )}
          </div>

          {!baseline || Object.keys(baseline.features).length === 0 ? (
            <p className="text-sm text-slate-500">
              Process at least one rehabilitation session to compute personalised baseline metrics.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-3 font-medium">Metric</th>
                    <th className="py-2 pr-3 font-medium">Median</th>
                    <th className="py-2 pr-3 font-medium">MAD Scale</th>
                    <th className="py-2 font-medium">Observed Range</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {Object.entries(baseline.features)
                    .filter(([key]) => key in FEATURE_LABELS)
                    .map(([key, feat]) => (
                      <tr key={key}>
                        <td className="py-2 pr-3 font-medium text-slate-800">
                          {FEATURE_LABELS[key]}
                        </td>
                        <td className="py-2 pr-3 font-semibold text-brand-700">
                          {feat.median.toFixed(2)}
                        </td>
                        <td className="py-2 pr-3 text-slate-600">± {feat.mad_scale.toFixed(2)}</td>
                        <td className="py-2 text-slate-600">
                          {feat.min_val.toFixed(1)} – {feat.max_val.toFixed(1)}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <SystemStatusCard />
      </div>
    </div>
  )
}
