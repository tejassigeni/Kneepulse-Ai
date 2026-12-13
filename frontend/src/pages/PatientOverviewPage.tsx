import { Link } from 'react-router-dom'
import { ExperimentalForecastCard } from '../components/ExperimentalForecastCard'
import { KpiGrid } from '../components/KpiGrid'
import { MovementAlertsPanel } from '../components/MovementAlertsPanel'
import { RecoveryTrendChart } from '../components/RecoveryTrendChart'
import { RomVisualisationCard } from '../components/RomVisualisationCard'
import type { PatientDashboardState } from '../hooks/usePatientDashboard'
import { buildRecoveryTrend, formatDateTime, formatExerciseName } from '../lib/metrics'

export function PatientOverviewPage({ state }: { state: PatientDashboardState }) {
  const {
    selectedPatient,
    sessions,
    metricsBySessionId,
    symptomsBySessionId,
    baseline,
    anomalies,
    predictions,
    busyAction,
    generatePredictions,
    loading,
  } = state

  if (!loading && !selectedPatient) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
        <h1 className="text-lg font-semibold text-slate-900">No patients registered yet</h1>
        <p className="mt-1 text-sm text-slate-500">
          Create a patient via the API or stream a simulated session using the sensor simulator.
        </p>
      </div>
    )
  }

  const processedSessions = sessions.filter((s) => metricsBySessionId[s.id]?.isProcessed)
  const latestSession = processedSessions[0] ?? sessions[0]
  const latestMetrics = latestSession ? metricsBySessionId[latestSession.id] : undefined
  const trendPoints = buildRecoveryTrend(sessions, metricsBySessionId, symptomsBySessionId)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Rehabilitation Overview{selectedPatient ? ` · ${selectedPatient.display_name}` : ''}
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Personalised knee movement progress, recovery trends, and deviation alerts
          </p>
        </div>
        <Link
          to="/patient/sessions"
          className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
        >
          View Sessions &amp; Log Symptoms
        </Link>
      </div>

      <KpiGrid
        sessions={sessions}
        metricsBySessionId={metricsBySessionId}
        baseline={baseline}
        anomalies={anomalies}
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <RecoveryTrendChart points={trendPoints} baseline={baseline} />
        </div>
        <ExperimentalForecastCard
          predictions={predictions}
          onGenerate={generatePredictions}
          busyAction={busyAction}
          processedSessionCount={processedSessions.length}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <RomVisualisationCard
          metrics={latestMetrics}
          title={
            latestSession
              ? `Latest Session ROM (${formatExerciseName(latestSession.exercise_type)} · ${formatDateTime(latestSession.started_at)})`
              : 'Latest Session ROM'
          }
        />
        <MovementAlertsPanel anomalies={anomalies.slice(0, 5)} />
      </div>
    </div>
  )
}
