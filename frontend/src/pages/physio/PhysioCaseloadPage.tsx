import { useNavigate } from 'react-router-dom'
import type { PhysioDashboardState } from '../../hooks/usePhysioDashboard'
import { formatDateTime, formatDeg } from '../../lib/metrics'

export function PhysioCaseloadPage({ state }: { state: PhysioDashboardState }) {
  const navigate = useNavigate()
  const { caseload, selectedPhysio, setSelectedPatientId, loading } = state

  const totalAlerts = caseload.reduce((acc, row) => acc + row.unreviewedAlerts, 0)
  const establishedCount = caseload.filter((row) => row.baselineEstablished).length
  const totalSessions = caseload.reduce((acc, row) => acc + row.sessionCount, 0)

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Caseload Overview{selectedPhysio ? ` · ${selectedPhysio.display_name}` : ''}
        </h1>
        <p className="mt-0.5 text-sm text-slate-500">
          Assigned rehabilitation patients, baseline status, latest ROM, and unreviewed movement alerts
        </p>
      </div>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="text-xs font-medium text-slate-500 uppercase">Assigned Patients</div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{caseload.length}</div>
          <div className="mt-1 text-xs text-slate-500">Scoped by active RBAC assignment</div>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="text-xs font-medium text-slate-500 uppercase">Unreviewed Alerts</div>
          <div className="mt-2 text-2xl font-bold text-rose-700">{totalAlerts}</div>
          <div className="mt-1 text-xs text-slate-500">Across assigned patients</div>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="text-xs font-medium text-slate-500 uppercase">Established Baselines</div>
          <div className="mt-2 text-2xl font-bold text-teal-700">
            {establishedCount} / {caseload.length}
          </div>
          <div className="mt-1 text-xs text-slate-500">Requires ≥ 3 processed sessions</div>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="text-xs font-medium text-slate-500 uppercase">Total Sessions</div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{totalSessions}</div>
          <div className="mt-1 text-xs text-slate-500">Recorded across caseload</div>
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
        <h2 className="mb-4 text-base font-semibold text-slate-900">Assigned Patients</h2>

        {!loading && caseload.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-8 text-center text-sm text-slate-500">
            No patients assigned to this physiotherapist yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs text-slate-500 uppercase">
                  <th className="py-2.5 pr-4 font-medium">Patient</th>
                  <th className="py-2.5 pr-4 font-medium">Sessions</th>
                  <th className="py-2.5 pr-4 font-medium">Latest ROM</th>
                  <th className="py-2.5 pr-4 font-medium">Baseline</th>
                  <th className="py-2.5 pr-4 font-medium">Consistency</th>
                  <th className="py-2.5 pr-4 font-medium">Alerts</th>
                  <th className="py-2.5 pr-4 font-medium">Last Activity</th>
                  <th className="py-2.5 font-medium">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {caseload.map((row) => (
                  <tr key={row.patient.id} className="hover:bg-slate-50/80">
                    <td className="py-3 pr-4">
                      <div className="font-semibold text-slate-900">{row.patient.display_name}</div>
                      <div className="font-mono text-xs text-slate-500">
                        {row.patient.patient_code}
                      </div>
                    </td>
                    <td className="py-3 pr-4 text-xs text-slate-700">
                      {row.processedCount} / {row.sessionCount} processed
                    </td>
                    <td className="py-3 pr-4 font-semibold text-teal-700">
                      {formatDeg(row.latestRom)}
                    </td>
                    <td className="py-3 pr-4 text-xs">
                      <span className="font-medium text-slate-800">{formatDeg(row.baselineRom)}</span>{' '}
                      <span
                        className={`ml-1 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          row.baselineEstablished
                            ? 'bg-emerald-100 text-emerald-800'
                            : 'bg-amber-100 text-amber-800'
                        }`}
                      >
                        {row.baselineEstablished ? 'Established' : 'Learning'}
                      </span>
                    </td>
                    <td className="py-3 pr-4 text-xs text-slate-700">
                      {row.latestConsistency !== null ? `${row.latestConsistency.toFixed(1)} / 100` : '—'}
                    </td>
                    <td className="py-3 pr-4">
                      {row.unreviewedAlerts > 0 ? (
                        <span className="rounded-full bg-rose-100 px-2.5 py-0.5 text-xs font-semibold text-rose-800">
                          {row.unreviewedAlerts} unreviewed
                        </span>
                      ) : (
                        <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-medium text-emerald-800">
                          Clear
                        </span>
                      )}
                    </td>
                    <td className="py-3 pr-4 text-xs text-slate-500">
                      {formatDateTime(row.lastSessionAt)}
                    </td>
                    <td className="py-3">
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedPatientId(row.patient.id)
                          navigate('/physio/patient')
                        }}
                        className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800"
                      >
                        Open Workspace
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
