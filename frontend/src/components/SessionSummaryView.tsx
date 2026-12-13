import { Link } from 'react-router-dom'
import type { SessionSummaryResponse } from '../lib/api'
import { formatDateTime, formatDeg, formatExerciseName } from '../lib/metrics'
import { PerformanceScoreCard } from './PerformanceScoreCard'

export function SessionSummaryView({
  summary,
  onStartAnother,
}: {
  summary: SessionSummaryResponse
  onStartAnother?: () => void
}) {
  const romDelta = summary.previous_session_comparison?.deltas.find(
    (d) => d.metric_name === 'overall_rom_deg',
  )
  const consDelta = summary.previous_session_comparison?.deltas.find(
    (d) => d.metric_name === 'consistency_score',
  )

  return (
    <div className="space-y-5">
      <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
                Session Summary Saved
              </span>
              {summary.is_simulated && (
                <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800">
                  Simulated Session Data
                </span>
              )}
            </div>
            <h2 className="mt-2 text-lg font-bold text-slate-900">
              {summary.plan?.title ?? formatExerciseName(summary.session.exercise_type)}
            </h2>
            <p className="text-xs text-slate-600">
              Limb: <span className="capitalize">{summary.session.affected_limb}</span> · Completed{' '}
              {formatDateTime(summary.session.ended_at ?? summary.session.started_at)}
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            {onStartAnother && (
              <button
                type="button"
                onClick={onStartAnother}
                className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                New Live Session
              </button>
            )}
            <Link
              to={`/patient/performance?sessionId=${summary.session.id}`}
              className="rounded-lg border border-brand-200 bg-brand-50 px-3.5 py-2 text-xs font-semibold text-brand-700 hover:bg-brand-100"
            >
              My Performance Report →
            </Link>
            <Link
              to="/patient/sessions"
              className="rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-700"
            >
              Log Symptoms &amp; Full Report
            </Link>
          </div>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="text-xs text-slate-500">Total Repetitions</div>
          <div className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
            {summary.total_repetitions}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="text-xs text-slate-500">Session Duration</div>
          <div className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
            {summary.duration_s.toFixed(1)}s
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="text-xs text-slate-500">Average Rep ROM</div>
          <div className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
            {formatDeg(summary.average_rom_deg)}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="text-xs text-slate-500">Max Measured ROM</div>
          <div className="mt-1 text-2xl font-bold tabular-nums text-brand-700">
            {formatDeg(summary.max_measured_rom_deg)}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="text-xs text-slate-500">Movement Consistency</div>
          <div className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
            {summary.movement_consistency_score !== null
              ? `${summary.movement_consistency_score.toFixed(1)}%`
              : '—'}
          </div>
        </div>
      </div>

      <PerformanceScoreCard score={summary.performance_score} />

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-semibold text-slate-900">
            Detected Deviations ({summary.anomalies.length})
          </h3>
          {summary.anomalies.length === 0 ? (
            <p className="mt-2 text-xs text-emerald-700">
              No movement deviations flagged relative to your personalised baseline.
            </p>
          ) : (
            <ul className="mt-2 space-y-2">
              {summary.anomalies.map((a) => (
                <li
                  key={a.id}
                  className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
                >
                  <div className="font-semibold">
                    {a.anomaly_type.replaceAll('_', ' ')} · severity: {a.severity} (score{' '}
                    {a.detection_score.toFixed(2)})
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-semibold text-slate-900">Comparison vs Previous Session</h3>
          {!summary.previous_session_comparison ? (
            <p className="mt-2 text-xs text-slate-500">
              Complete at least two processed sessions to see automated session-over-session deltas.
            </p>
          ) : (
            <div className="mt-2 space-y-2 text-xs text-slate-700">
              {romDelta && (
                <div className="flex justify-between rounded-lg bg-slate-50 px-3 py-2">
                  <span>Overall ROM change</span>
                  <span className="font-semibold tabular-nums">
                    {romDelta.delta >= 0 ? '+' : ''}
                    {romDelta.delta.toFixed(1)}°
                  </span>
                </div>
              )}
              {consDelta && (
                <div className="flex justify-between rounded-lg bg-slate-50 px-3 py-2">
                  <span>Movement consistency change</span>
                  <span className="font-semibold tabular-nums">
                    {consDelta.delta >= 0 ? '+' : ''}
                    {consDelta.delta.toFixed(1)} pts
                  </span>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
