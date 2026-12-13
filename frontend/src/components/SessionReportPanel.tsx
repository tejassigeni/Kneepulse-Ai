import type {
  AnomalyEvent,
  RehabilitationSession,
  SymptomReport,
  SymptomReportCreate,
} from '../lib/api'
import {
  formatDateTime,
  formatDeg,
  formatExerciseName,
  type ParsedSessionMetrics,
} from '../lib/metrics'
import { MovementAlertsPanel } from './MovementAlertsPanel'
import { PerformanceScoreCard } from './PerformanceScoreCard'
import { RomVisualisationCard } from './RomVisualisationCard'
import { SymptomLogCard } from './SymptomLogCard'

interface SessionReportPanelProps {
  session: RehabilitationSession
  metrics: ParsedSessionMetrics | undefined
  anomalies: AnomalyEvent[]
  symptoms: SymptomReport[]
  busyAction: string | null
  onProcessSession: (sessionId: string) => Promise<void>
  onDetectAnomalies: (sessionId: string) => Promise<void>
  onLogSymptom: (sessionId: string, payload: SymptomReportCreate) => Promise<void>
}

function MetricCell({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-100 bg-slate-50/80 p-3">
      <div className="text-[11px] font-medium text-slate-500">{label}</div>
      <div className="mt-0.5 text-base font-semibold text-slate-900">{value}</div>
    </div>
  )
}

export function SessionReportPanel({
  session,
  metrics,
  anomalies,
  symptoms,
  busyAction,
  onProcessSession,
  onDetectAnomalies,
  onLogSymptom,
}: SessionReportPanelProps) {
  const s = metrics?.summary ?? {}
  const sessionAnomalies = anomalies.filter((a) => a.session_id === session.id)

  const exportReportJson = () => {
    const payload = {
      session,
      summary_metrics: s,
      repetitions: metrics?.repetitions ?? [],
      anomalies: sessionAnomalies,
      symptoms,
      disclaimer: 'Simulated/research engineering output. Not a medical diagnosis.',
    }
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `kneepulse-session-${session.id.slice(0, 8)}.json`
    link.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-bold text-slate-900">
                {formatExerciseName(session.exercise_type)}
              </h2>
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700 capitalize">
                {session.affected_limb} knee
              </span>
              <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800 uppercase">
                {session.data_source}
              </span>
              <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-medium text-emerald-800 capitalize">
                {session.status}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Started {formatDateTime(session.started_at)}
              {session.ended_at ? ` · Ended ${formatDateTime(session.ended_at)}` : ''}
            </p>
            {session.notes && <p className="mt-2 text-sm text-slate-600">{session.notes}</p>}
          </div>

          <div className="no-print flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => void onProcessSession(session.id)}
              disabled={busyAction !== null}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {busyAction === 'process-session'
                ? 'Processing…'
                : metrics?.isProcessed
                  ? 'Reprocess Metrics'
                  : 'Process Session'}
            </button>
            <button
              type="button"
              onClick={() => void onDetectAnomalies(session.id)}
              disabled={busyAction !== null || !metrics?.isProcessed}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {busyAction === 'detect-anomalies' ? 'Checking…' : 'Check Deviations'}
            </button>
            <button
              type="button"
              onClick={exportReportJson}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Export JSON
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
            >
              Print Report
            </button>
          </div>
        </div>

        {metrics?.isProcessed ? (
          <div className="mt-5 grid gap-3 sm:grid-cols-3 lg:grid-cols-4">
            <MetricCell label="Overall ROM" value={formatDeg(s['overall_rom_deg'])} />
            <MetricCell label="Mean Rep ROM" value={formatDeg(s['mean_rep_rom_deg'])} />
            <MetricCell label="Max Flexion" value={formatDeg(s['max_flexion_deg'])} />
            <MetricCell label="Min Extension" value={formatDeg(s['min_extension_deg'])} />
            <MetricCell
              label="Repetitions"
              value={s['repetition_count'] !== undefined ? String(s['repetition_count']) : '—'}
            />
            <MetricCell
              label="Consistency"
              value={
                s['consistency_score'] !== undefined
                  ? `${s['consistency_score'].toFixed(1)} / 100`
                  : '—'
              }
            />
            <MetricCell
              label="Ext / Flex Speed"
              value={
                s['mean_extension_speed_dps'] !== undefined
                  ? `${s['mean_extension_speed_dps'].toFixed(0)} / ${(s['mean_flexion_speed_dps'] ?? 0).toFixed(0)} °/s`
                  : '—'
              }
            />
            <MetricCell
              label="Cadence / Pauses"
              value={`${(s['cadence_rpm'] ?? 0).toFixed(1)} rpm · ${s['pause_count'] ?? 0} pauses`}
            />
          </div>
        ) : (
          <div className="mt-5 rounded-xl border border-dashed border-slate-200 bg-slate-50 p-4 text-sm text-slate-500">
            This session has not been processed yet. Click <strong>Process Session</strong> to compute
            movement metrics from stored raw IMU samples.
          </div>
        )}
      </section>

      <RomVisualisationCard metrics={metrics} title="Session Repetition ROM Breakdown" />

      {metrics && metrics.repetitions.length > 0 && (
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
          <h3 className="mb-3 text-base font-semibold text-slate-900">Repetition Table</h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3 font-medium">Rep</th>
                  <th className="py-2 pr-3 font-medium">Start</th>
                  <th className="py-2 pr-3 font-medium">Min Ext</th>
                  <th className="py-2 pr-3 font-medium">Return</th>
                  <th className="py-2 pr-3 font-medium">ROM</th>
                  <th className="py-2 pr-3 font-medium">Duration</th>
                  <th className="py-2 pr-3 font-medium">Ext Speed</th>
                  <th className="py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {metrics.repetitions.map((rep) => (
                  <tr key={rep.rep_index}>
                    <td className="py-2 pr-3 font-semibold text-slate-900">#{rep.rep_index + 1}</td>
                    <td className="py-2 pr-3">{formatDeg(rep.start_flexion_deg)}</td>
                    <td className="py-2 pr-3">{formatDeg(rep.min_extension_deg)}</td>
                    <td className="py-2 pr-3">{formatDeg(rep.return_flexion_deg)}</td>
                    <td className="py-2 pr-3 font-semibold text-brand-700">{formatDeg(rep.rom_deg)}</td>
                    <td className="py-2 pr-3">{rep.total_duration_s.toFixed(2)} s</td>
                    <td className="py-2 pr-3">{rep.mean_extension_speed_dps.toFixed(1)} °/s</td>
                    <td className="py-2">
                      {rep.pause_detected ? (
                        <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                          Pause
                        </span>
                      ) : rep.is_partial_rep ? (
                        <span className="rounded-full bg-rose-100 px-2 py-0.5 text-[11px] font-medium text-rose-800">
                          Partial
                        </span>
                      ) : (
                        <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-medium text-emerald-800">
                          Normal
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <PerformanceScoreCard score={metrics?.performanceScore} />

      <MovementAlertsPanel
        anomalies={sessionAnomalies}
        title="Deviations Flagged in This Session"
      />

      <SymptomLogCard
        key={session.id}
        sessionId={session.id}
        reports={symptoms}
        onSubmit={onLogSymptom}
        busyAction={busyAction}
      />
    </div>
  )
}
