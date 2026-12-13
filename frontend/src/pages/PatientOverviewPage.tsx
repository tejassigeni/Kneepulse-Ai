import { Link } from 'react-router-dom'
import { ExperimentalForecastCard } from '../components/ExperimentalForecastCard'
import { KpiGrid } from '../components/KpiGrid'
import { MovementAlertsPanel } from '../components/MovementAlertsPanel'
import { PerformanceScoreCard } from '../components/PerformanceScoreCard'
import { RecoveryTrendChart } from '../components/RecoveryTrendChart'
import { RomVisualisationCard } from '../components/RomVisualisationCard'
import type { PatientDashboardState } from '../hooks/usePatientDashboard'
import { buildRecoveryTrend, formatDateTime, formatExerciseName } from '../lib/metrics'

export function PatientOverviewPage({ state }: { state: PatientDashboardState }) {
  const {
    selectedPatient,
    plans,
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
  const activePlans = plans.filter((p) => p.status === 'active')

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Rehabilitation Overview{selectedPatient ? ` · ${selectedPatient.display_name}` : ''}
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Assigned exercise plans, live simulated sessions, recovery trends, and deviation alerts
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/patient/live"
            className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700"
          >
            Start Exercise Session
          </Link>
          <Link
            to="/patient/performance"
            className="rounded-lg border border-brand-200 bg-brand-50 px-4 py-2 text-sm font-semibold text-brand-700 hover:bg-brand-100"
          >
            My Performance Report
          </Link>
          <Link
            to="/patient/sessions"
            className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
          >
            View Sessions &amp; Log Symptoms
          </Link>
        </div>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Assigned Exercise Plans</h2>
            <p className="text-xs text-slate-500">
              Clinician-configured instructions and movement targets for your rehabilitation
            </p>
          </div>
          <span className="rounded-full bg-teal-50 px-2.5 py-0.5 text-[11px] font-medium text-teal-800">
            Clinician-Configured Targets
          </span>
        </div>

        {activePlans.length === 0 ? (
          <p className="mt-3 text-xs text-slate-500">
            No active clinician exercise plan assigned yet. You can still run a standard seated knee
            flexion &amp; extension simulated session from Live Exercise Session.
          </p>
        ) : (
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {activePlans.map((plan) => (
              <div
                key={plan.id}
                className="flex flex-col justify-between rounded-xl border border-slate-200 bg-slate-50/70 p-4"
              >
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-slate-900">{plan.title}</h3>
                    <span className="rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700 capitalize">
                      {plan.affected_limb} knee
                    </span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-slate-700">{plan.instructions}</p>
                  <div className="mt-3 grid grid-cols-3 gap-2 text-center text-[11px]">
                    <div className="rounded-lg bg-white px-2 py-1.5">
                      <div className="text-slate-400">Target ROM</div>
                      <div className="font-semibold text-slate-900">{plan.target_rom_deg}°</div>
                    </div>
                    <div className="rounded-lg bg-white px-2 py-1.5">
                      <div className="text-slate-400">Repetitions</div>
                      <div className="font-semibold text-slate-900">{plan.target_repetitions}</div>
                    </div>
                    <div className="rounded-lg bg-white px-2 py-1.5">
                      <div className="text-slate-400">Tempo</div>
                      <div className="font-semibold text-slate-900">
                        {plan.target_rep_duration_s}s/rep
                      </div>
                    </div>
                  </div>
                </div>
                <div className="mt-4 flex items-center justify-between border-t border-slate-200 pt-3">
                  <span className="text-[11px] text-slate-500">
                    Goal: {plan.target_sessions_per_week} sessions/week
                  </span>
                  <Link
                    to={`/patient/live?planId=${plan.id}`}
                    className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700"
                  >
                    Start This Plan →
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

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

      {latestMetrics?.performanceScore && (
        <PerformanceScoreCard score={latestMetrics.performanceScore} compact />
      )}
    </div>
  )
}
