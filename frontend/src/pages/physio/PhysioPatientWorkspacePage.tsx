import { useState } from 'react'
import { ExperimentalForecastCard } from '../../components/ExperimentalForecastCard'
import { PerformanceScoreCard } from '../../components/PerformanceScoreCard'
import { RecoveryTrendChart } from '../../components/RecoveryTrendChart'
import { RomVisualisationCard } from '../../components/RomVisualisationCard'
import { AnomalyReviewPanel } from '../../components/physio/AnomalyReviewPanel'
import { DetailedPerformanceReportPanel } from '../../components/physio/DetailedPerformanceReportPanel'
import { ExercisePlanEditor } from '../../components/physio/ExercisePlanEditor'
import { ProgressReportPanel } from '../../components/physio/ProgressReportPanel'
import { SessionComparisonCard } from '../../components/physio/SessionComparisonCard'
import type { PhysioDashboardState } from '../../hooks/usePhysioDashboard'
import {
  buildRecoveryTrend,
  formatDateTime,
  formatDeg,
  formatExerciseName,
} from '../../lib/metrics'

type WorkspaceTab = 'analytics' | 'perf_report' | 'plans' | 'compare' | 'anomalies' | 'predictions' | 'report'

const TABS: { id: WorkspaceTab; label: string }[] = [
  { id: 'analytics', label: 'History & Analytics' },
  { id: 'perf_report', label: 'Performance Report' },
  { id: 'plans', label: 'Exercise Plan & Targets' },
  { id: 'compare', label: 'Session Comparison' },
  { id: 'anomalies', label: 'AI Anomaly Reports' },
  { id: 'predictions', label: 'Experimental Predictions' },
  { id: 'report', label: 'Progress Report' },
]

export function PhysioPatientWorkspacePage({ state }: { state: PhysioDashboardState }) {
  const [tab, setTab] = useState<WorkspaceTab>('analytics')
  const {
    caseload,
    selectedPhysio,
    selectedPatient,
    selectedPatientId,
    setSelectedPatientId,
    plans,
    sessions,
    metricsBySessionId,
    symptomsBySessionId,
    baseline,
    anomalies,
    predictions,
    comparison,
    busyAction,
    createPlan,
    updatePlan,
    reviewAnomaly,
    compareSessions,
    processSession,
    detectSessionAnomalies,
    generatePredictions,
  } = state

  if (!selectedPatient) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
        No assigned patient selected. Assign a patient to this physiotherapist to view clinical analytics.
      </div>
    )
  }

  const processedSessions = sessions.filter((s) => metricsBySessionId[s.id]?.isProcessed)
  const latestSession = processedSessions[0] ?? sessions[0]
  const trendPoints = buildRecoveryTrend(sessions, metricsBySessionId, symptomsBySessionId)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-bold text-slate-900">{selectedPatient.display_name}</h1>
            <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-600">
              {selectedPatient.patient_code}
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            {sessions.length} total session(s) · {processedSessions.length} processed ·{' '}
            {anomalies.filter((a) => a.review_status === 'unreviewed').length} unreviewed alert(s)
          </p>
        </div>

        <div className="no-print flex items-center gap-2">
          <label htmlFor="workspace-patient-select" className="text-xs font-medium text-slate-500">
            Caseload Patient
          </label>
          <select
            id="workspace-patient-select"
            value={selectedPatientId ?? ''}
            onChange={(e) => setSelectedPatientId(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-medium"
          >
            {caseload.map((row) => (
              <option key={row.patient.id} value={row.patient.id}>
                {row.patient.display_name} ({row.patient.patient_code})
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="no-print flex flex-wrap gap-1.5 border-b border-slate-200 pb-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
              tab === t.id
                ? 'bg-teal-700 text-white'
                : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-100'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'analytics' && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-indigo-100 bg-indigo-50/70 px-4 py-2 text-xs text-indigo-900">
            <span>
              <strong>AI-Generated Observations (Non-Clinical):</strong> Computed from dual-IMU
              signal processing and personalised ML baselines; review alongside clinical judgement.
            </span>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <RecoveryTrendChart points={trendPoints} baseline={baseline} />
            <RomVisualisationCard
              metrics={latestSession ? metricsBySessionId[latestSession.id] : undefined}
              title={
                latestSession
                  ? `Latest Session ROM (${formatDateTime(latestSession.started_at)})`
                  : 'Latest Session ROM'
              }
            />
          </div>

          {latestSession && metricsBySessionId[latestSession.id]?.performanceScore && (
            <PerformanceScoreCard
              score={metricsBySessionId[latestSession.id].performanceScore}
              compact
            />
          )}

          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
            <h2 className="mb-3 text-base font-semibold text-slate-900">
              Individual Session History &amp; Movement Analytics
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-3 font-medium">Session Date</th>
                    <th className="py-2 pr-3 font-medium">Exercise / Limb</th>
                    <th className="py-2 pr-3 font-medium">Source</th>
                    <th className="py-2 pr-3 font-medium">Overall ROM</th>
                    <th className="py-2 pr-3 font-medium">Consistency</th>
                    <th className="py-2 pr-3 font-medium">Perf. Score</th>
                    <th className="py-2 pr-3 font-medium">Ext / Flex Speed</th>
                    <th className="py-2 font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {sessions.map((ses) => {
                    const m = metricsBySessionId[ses.id]
                    const s = m?.summary ?? {}
                    return (
                      <tr key={ses.id}>
                        <td className="py-2.5 pr-3 font-medium text-slate-900">
                          {formatDateTime(ses.started_at)}
                        </td>
                        <td className="py-2.5 pr-3 text-slate-600">
                          {formatExerciseName(ses.exercise_type)} ·{' '}
                          <span className="capitalize">{ses.affected_limb}</span>
                        </td>
                        <td className="py-2.5 pr-3 uppercase text-slate-500">{ses.data_source}</td>
                        <td className="py-2.5 pr-3 font-semibold text-teal-700">
                          {formatDeg(s['overall_rom_deg'])}
                        </td>
                        <td className="py-2.5 pr-3">
                          {s['consistency_score'] !== undefined
                            ? `${s['consistency_score'].toFixed(1)}`
                            : '—'}
                        </td>
                        <td className="py-2.5 pr-3 font-semibold text-indigo-700">
                          {s['exercise_performance_score'] !== undefined
                            ? `${s['exercise_performance_score'].toFixed(1)}/100`
                            : '—'}
                        </td>
                        <td className="py-2.5 pr-3">
                          {s['mean_extension_speed_dps'] !== undefined
                            ? `${s['mean_extension_speed_dps'].toFixed(0)} / ${(s['mean_flexion_speed_dps'] ?? 0).toFixed(0)} °/s`
                            : '—'}
                        </td>
                        <td className="py-2.5">
                          <div className="flex gap-1.5">
                            <button
                              type="button"
                              disabled={busyAction !== null}
                              onClick={() => void processSession(ses.id)}
                              className="rounded border border-slate-200 px-2 py-1 text-[11px] font-medium hover:bg-slate-50 disabled:opacity-50"
                            >
                              {m?.isProcessed ? 'Reprocess' : 'Process'}
                            </button>
                            <button
                              type="button"
                              disabled={busyAction !== null || !m?.isProcessed}
                              onClick={() => void detectSessionAnomalies(ses.id)}
                              className="rounded border border-slate-200 px-2 py-1 text-[11px] font-medium hover:bg-slate-50 disabled:opacity-50"
                            >
                              Detect Anomalies
                            </button>
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {tab === 'perf_report' && (
        <DetailedPerformanceReportPanel patientId={selectedPatient.id} sessions={sessions} />
      )}

      {tab === 'plans' && (
        <ExercisePlanEditor
          key={selectedPatient.id}
          patientId={selectedPatient.id}
          physiotherapistId={selectedPhysio?.id ?? null}
          plans={plans}
          busyAction={busyAction}
          onCreatePlan={createPlan}
          onUpdatePlan={updatePlan}
        />
      )}

      {tab === 'compare' && (
        <SessionComparisonCard
          sessions={sessions}
          metricsBySessionId={metricsBySessionId}
          comparison={comparison}
          busyAction={busyAction}
          onCompare={compareSessions}
        />
      )}

      {tab === 'anomalies' && (
        <AnomalyReviewPanel
          anomalies={anomalies}
          busyAction={busyAction}
          onReview={reviewAnomaly}
        />
      )}

      {tab === 'predictions' && (
        <div className="grid gap-6 lg:grid-cols-3">
          <ExperimentalForecastCard
            predictions={predictions}
            onGenerate={generatePredictions}
            busyAction={busyAction}
            processedSessionCount={processedSessions.length}
          />
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs lg:col-span-2">
            <h2 className="mb-3 text-base font-semibold text-slate-900">
              Stored Experimental Prediction History
            </h2>
            {predictions.length === 0 ? (
              <p className="text-sm text-slate-500">No predictions stored for this patient yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-2 pr-3 font-medium">Metric</th>
                      <th className="py-2 pr-3 font-medium">Forecast</th>
                      <th className="py-2 pr-3 font-medium">90% CI</th>
                      <th className="py-2 pr-3 font-medium">Status</th>
                      <th className="py-2 pr-3 font-medium">Model</th>
                      <th className="py-2 font-medium">Generated</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {predictions.map((p) => (
                      <tr key={p.id}>
                        <td className="py-2 pr-3 font-medium text-slate-800">{p.predicted_metric}</td>
                        <td className="py-2 pr-3 font-semibold text-violet-800">
                          {p.predicted_value.toFixed(1)} {p.unit}
                        </td>
                        <td className="py-2 pr-3 text-slate-600">
                          {p.confidence_interval_low !== null && p.confidence_interval_high !== null
                            ? `${p.confidence_interval_low.toFixed(1)} – ${p.confidence_interval_high.toFixed(1)}`
                            : '—'}
                        </td>
                        <td className="py-2 pr-3">
                          <span className="rounded-full bg-violet-100 px-2 py-0.5 text-[10px] font-semibold text-violet-800 uppercase">
                            {p.validation_status}
                          </span>
                        </td>
                        <td className="py-2 pr-3 font-mono text-slate-500">{p.model_version}</td>
                        <td className="py-2 text-slate-500">{formatDateTime(p.generated_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}

      {tab === 'report' && (
        <ProgressReportPanel
          patient={selectedPatient}
          physiotherapist={selectedPhysio}
          sessions={sessions}
          metricsBySessionId={metricsBySessionId}
          symptomsBySessionId={symptomsBySessionId}
          baseline={baseline}
          anomalies={anomalies}
          predictions={predictions}
        />
      )}
    </div>
  )
}
