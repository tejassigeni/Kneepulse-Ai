import { useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { RehabilitationSession, SessionComparison } from '../../lib/api'
import { formatDateTime, formatDeg, type ParsedSessionMetrics } from '../../lib/metrics'

interface SessionComparisonCardProps {
  sessions: RehabilitationSession[]
  metricsBySessionId: Record<string, ParsedSessionMetrics>
  comparison: SessionComparison | null
  busyAction: string | null
  onCompare: (sessionAId: string, sessionBId: string) => Promise<void>
}

const CHART_METRICS = new Set([
  'overall_rom_deg',
  'mean_rep_rom_deg',
  'consistency_score',
  'mean_extension_speed_dps',
  'mean_flexion_speed_dps',
])

const METRIC_LABELS: Record<string, string> = {
  overall_rom_deg: 'Overall ROM (°)',
  mean_rep_rom_deg: 'Mean Rep ROM (°)',
  max_flexion_deg: 'Max Flexion (°)',
  min_extension_deg: 'Min Extension (°)',
  rom_cv_pct: 'ROM CV (%)',
  mean_extension_speed_dps: 'Ext Speed (°/s)',
  mean_flexion_speed_dps: 'Flex Speed (°/s)',
  mean_rep_duration_s: 'Rep Duration (s)',
  consistency_score: 'Consistency (0-100)',
  pause_count: 'Pauses',
  partial_rep_count: 'Partial Reps',
  movement_smoothness_rms_jerk: 'RMS Jerk (°/s³)',
}

export function SessionComparisonCard({
  sessions,
  metricsBySessionId,
  comparison,
  busyAction,
  onCompare,
}: SessionComparisonCardProps) {
  const processed = [...sessions]
    .filter((s) => metricsBySessionId[s.id]?.isProcessed)
    .sort((a, b) => new Date(a.started_at).getTime() - new Date(b.started_at).getTime())

  const [sessionAId, setSessionAId] = useState<string>('')
  const [sessionBId, setSessionBId] = useState<string>('')

  const activeA = sessionAId && processed.some((s) => s.id === sessionAId)
    ? sessionAId
    : (processed[0]?.id ?? '')
  const activeB = sessionBId && processed.some((s) => s.id === sessionBId)
    ? sessionBId
    : (processed[processed.length - 1]?.id ?? '')

  const chartData =
    comparison?.deltas
      .filter((d) => CHART_METRICS.has(d.metric_name))
      .map((d) => ({
        name: METRIC_LABELS[d.metric_name] ?? d.metric_name,
        sessionA: Number(d.session_a_value.toFixed(1)),
        sessionB: Number(d.session_b_value.toFixed(1)),
      })) ?? []

  const romDelta = comparison?.summary['overall_rom_delta_deg']
  const consDelta = comparison?.summary['consistency_delta']
  const speedDelta = comparison?.summary['mean_extension_speed_delta_dps']

  return (
    <section className="space-y-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Session-to-Session Comparison</h2>
          <p className="text-xs text-slate-500">
            Compare baseline vs follow-up kinematics for the selected patient
          </p>
        </div>

        {processed.length >= 2 && (
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label htmlFor="compare-session-a" className="block text-[11px] font-medium text-slate-500">
                Session A (Baseline / Earlier)
              </label>
              <select
                id="compare-session-a"
                value={activeA}
                onChange={(e) => setSessionAId(e.target.value)}
                className="mt-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
              >
                {processed.map((s, idx) => (
                  <option key={s.id} value={s.id}>
                    #{idx + 1} · {formatDateTime(s.started_at)} (ROM{' '}
                    {formatDeg(metricsBySessionId[s.id]?.summary['overall_rom_deg'])})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="compare-session-b" className="block text-[11px] font-medium text-slate-500">
                Session B (Comparison / Later)
              </label>
              <select
                id="compare-session-b"
                value={activeB}
                onChange={(e) => setSessionBId(e.target.value)}
                className="mt-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
              >
                {processed.map((s, idx) => (
                  <option key={s.id} value={s.id}>
                    #{idx + 1} · {formatDateTime(s.started_at)} (ROM{' '}
                    {formatDeg(metricsBySessionId[s.id]?.summary['overall_rom_deg'])})
                  </option>
                ))}
              </select>
            </div>

            <button
              type="button"
              onClick={() => void onCompare(activeA, activeB)}
              disabled={busyAction !== null || !activeA || !activeB || activeA === activeB}
              className="rounded-lg bg-teal-700 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
            >
              {busyAction === 'compare-sessions' ? 'Comparing…' : 'Compare Sessions'}
            </button>
          </div>
        )}
      </div>

      {processed.length < 2 ? (
        <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-6 text-center text-sm text-slate-500">
          At least 2 processed sessions are needed to compare movement metrics.
        </div>
      ) : !comparison ? (
        <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-6 text-center text-sm text-slate-500">
          Select two distinct sessions above and click <strong>Compare Sessions</strong>.
        </div>
      ) : (
        <div className="space-y-5">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
              <div className="text-xs text-slate-500">Overall ROM Change (B − A)</div>
              <div
                className={`mt-1 text-xl font-bold ${
                  typeof romDelta === 'number' && romDelta < -5
                    ? 'text-rose-700'
                    : 'text-emerald-700'
                }`}
              >
                {typeof romDelta === 'number'
                  ? `${romDelta >= 0 ? '+' : ''}${romDelta.toFixed(1)}°`
                  : '—'}
              </div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
              <div className="text-xs text-slate-500">Consistency Change</div>
              <div className="mt-1 text-xl font-bold text-slate-900">
                {typeof consDelta === 'number'
                  ? `${consDelta >= 0 ? '+' : ''}${consDelta.toFixed(1)}`
                  : '—'}
              </div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
              <div className="text-xs text-slate-500">Extension Speed Change</div>
              <div className="mt-1 text-xl font-bold text-slate-900">
                {typeof speedDelta === 'number'
                  ? `${speedDelta >= 0 ? '+' : ''}${speedDelta.toFixed(1)} °/s`
                  : '—'}
              </div>
            </div>
          </div>

          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748b' }} />
                <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Bar dataKey="sessionA" name="Session A" fill="#64748b" radius={[4, 4, 0, 0]} />
                <Bar dataKey="sessionB" name="Session B" fill="#0f766e" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3 font-medium">Metric</th>
                  <th className="py-2 pr-3 font-medium">Session A</th>
                  <th className="py-2 pr-3 font-medium">Session B</th>
                  <th className="py-2 pr-3 font-medium">Delta</th>
                  <th className="py-2 font-medium">% Change</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {comparison.deltas.map((d) => (
                  <tr key={d.metric_name}>
                    <td className="py-2 pr-3 font-medium text-slate-800">
                      {METRIC_LABELS[d.metric_name] ?? d.metric_name}
                    </td>
                    <td className="py-2 pr-3">{d.session_a_value.toFixed(2)}</td>
                    <td className="py-2 pr-3">{d.session_b_value.toFixed(2)}</td>
                    <td
                      className={`py-2 pr-3 font-semibold ${
                        d.delta < 0 ? 'text-rose-700' : d.delta > 0 ? 'text-emerald-700' : 'text-slate-600'
                      }`}
                    >
                      {d.delta >= 0 ? '+' : ''}
                      {d.delta.toFixed(2)}
                    </td>
                    <td className="py-2 text-slate-500">
                      {d.pct_change !== null ? `${d.pct_change >= 0 ? '+' : ''}${d.pct_change.toFixed(1)}%` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  )
}
