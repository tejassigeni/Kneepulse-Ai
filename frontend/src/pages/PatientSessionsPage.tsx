import { SessionReportPanel } from '../components/SessionReportPanel'
import type { PatientDashboardState } from '../hooks/usePatientDashboard'
import { formatDateTime, formatDeg, formatExerciseName } from '../lib/metrics'

export function PatientSessionsPage({ state }: { state: PatientDashboardState }) {
  const {
    sessions,
    selectedSessionId,
    setSelectedSessionId,
    metricsBySessionId,
    symptomsBySessionId,
    anomalies,
    busyAction,
    processSession,
    detectSessionAnomalies,
    logSymptom,
  } = state

  const selectedSession = sessions.find((s) => s.id === selectedSessionId) ?? sessions[0] ?? null

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Exercise Sessions &amp; Reports
        </h1>
        <p className="mt-0.5 text-sm text-slate-500">
          Inspect session kinematics, ROM visualisations, movement alerts, and log symptoms
        </p>
      </div>

      {sessions.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
          No rehabilitation sessions recorded for this patient yet.
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <aside className="no-print lg:col-span-4">
            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
              <h2 className="mb-3 px-1 text-sm font-semibold text-slate-900">
                Session History ({sessions.length})
              </h2>
              <ul className="space-y-2">
                {sessions.map((ses) => {
                  const parsed = metricsBySessionId[ses.id]
                  const rom = parsed?.summary['overall_rom_deg']
                  const reps = parsed?.summary['repetition_count']
                  const active = selectedSession?.id === ses.id
                  const sesAnoms = anomalies.filter((a) => a.session_id === ses.id).length

                  return (
                    <li key={ses.id}>
                      <button
                        type="button"
                        onClick={() => setSelectedSessionId(ses.id)}
                        className={`w-full rounded-xl border p-3.5 text-left transition ${
                          active
                            ? 'border-brand-500 bg-brand-50/70 ring-1 ring-brand-500'
                            : 'border-slate-200 bg-white hover:bg-slate-50'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-slate-900">
                            {formatDateTime(ses.started_at)}
                          </span>
                          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600 uppercase">
                            {ses.data_source}
                          </span>
                        </div>
                        <div className="mt-1 text-xs text-slate-600">
                          {formatExerciseName(ses.exercise_type)} ·{' '}
                          <span className="capitalize">{ses.affected_limb}</span>
                        </div>
                        <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
                          {parsed?.isProcessed ? (
                            <>
                              <span className="rounded-md bg-brand-100 px-2 py-0.5 font-semibold text-brand-700">
                                ROM {formatDeg(rom)}
                              </span>
                              <span className="rounded-md bg-slate-100 px-2 py-0.5 text-slate-700">
                                {reps ?? 0} reps
                              </span>
                            </>
                          ) : (
                            <span className="rounded-md bg-amber-100 px-2 py-0.5 text-amber-800">
                              Unprocessed
                            </span>
                          )}
                          {sesAnoms > 0 && (
                            <span className="rounded-md bg-rose-100 px-2 py-0.5 font-medium text-rose-700">
                              {sesAnoms} alert{sesAnoms > 1 ? 's' : ''}
                            </span>
                          )}
                        </div>
                      </button>
                    </li>
                  )
                })}
              </ul>
            </div>
          </aside>

          <div className="lg:col-span-8">
            {selectedSession && (
              <SessionReportPanel
                session={selectedSession}
                metrics={metricsBySessionId[selectedSession.id]}
                anomalies={anomalies}
                symptoms={symptomsBySessionId[selectedSession.id] ?? []}
                busyAction={busyAction}
                onProcessSession={processSession}
                onDetectAnomalies={detectSessionAnomalies}
                onLogSymptom={logSymptom}
              />
            )}
          </div>
        </div>
      )}
    </div>
  )
}
