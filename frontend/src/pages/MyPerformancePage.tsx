import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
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
import { PerformanceScoreCard } from '../components/PerformanceScoreCard'
import type { PatientDashboardState } from '../hooks/usePatientDashboard'
import {
  ApiError,
  reportsApi,
  type PerformanceReport,
  type PerformanceReportListItem,
} from '../lib/api'
import { formatDateTime, formatDeg, formatExerciseName } from '../lib/metrics'

const STATUS_PILL: Record<string, string> = {
  on_target: 'bg-emerald-100 text-emerald-800',
  below_target: 'bg-amber-100 text-amber-800',
  above_target: 'bg-amber-100 text-amber-800',
  different_from_baseline: 'bg-sky-100 text-sky-800',
  needs_physiotherapist_review: 'bg-rose-100 text-rose-800',
  insufficient_data: 'bg-slate-100 text-slate-600',
}

const STATUS_LABEL: Record<string, string> = {
  on_target: 'On Target',
  below_target: 'Below Prescribed Target',
  above_target: 'Above Prescribed Target',
  different_from_baseline: 'Different From Baseline',
  needs_physiotherapist_review: 'Needs Physiotherapist Review',
  insufficient_data: 'Insufficient Data',
}

function fmtCell(v: number | null, unit: string): string {
  if (v === null || v === undefined) return '—'
  if (unit === 'deg') return `${v.toFixed(1)}°`
  if (unit === 'deg/s') return `${v.toFixed(1)}°/s`
  if (unit === 's') return `${v.toFixed(2)}s`
  if (unit === 'count') return `${Math.round(v)}`
  if (unit === 'score_0_100') return `${v.toFixed(1)}/100`
  return `${v.toFixed(2)}`
}

export function MyPerformancePage({ state }: { state: PatientDashboardState }) {
  const [searchParams] = useSearchParams()
  const { selectedPatientId, sessions, selectedSessionId, setSelectedSessionId } = state

  const requestedSession = searchParams.get('sessionId')
  const activeSessionId = requestedSession || selectedSessionId || sessions[0]?.id || null

  const [report, setReport] = useState<PerformanceReport | null>(null)
  const [history, setHistory] = useState<PerformanceReportListItem[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!selectedPatientId) return
    let cancelled = false
    reportsApi
      .listForPatient(selectedPatientId, 50, 0)
      .then((res) => {
        if (!cancelled) setHistory(res.items)
      })
      .catch(() => {
        // Ignore history fetch errors; primary report load surfaces errors if needed.
      })
    return () => {
      cancelled = true
    }
  }, [selectedPatientId])

  useEffect(() => {
    if (!activeSessionId) return
    let cancelled = false
    reportsApi
      .getForSession(activeSessionId)
      .then((rep) => {
        if (!cancelled) {
          setReport(rep)
          setError(null)
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof ApiError || err instanceof Error ? err.message : 'Failed to load performance report.')
        }
      })
    return () => {
      cancelled = true
    }
  }, [activeSessionId])

  async function handleSelectSnapshot(reportId: string) {
    setBusy(true)
    setError(null)
    try {
      const rep = await reportsApi.getById(reportId)
      setReport(rep)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load snapshot.')
    } finally {
      setBusy(false)
    }
  }

  async function handleRegenerate() {
    if (!activeSessionId) return
    setBusy(true)
    setError(null)
    try {
      const rep = await reportsApi.generateForSession(activeSessionId)
      setReport(rep)
      if (selectedPatientId) {
        const listRes = await reportsApi.listForPatient(selectedPatientId, 50, 0)
        setHistory(listRes.items)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to generate report snapshot.')
    } finally {
      setBusy(false)
    }
  }

  const snap = report?.report_snapshot
  const chartRows = useMemo(() => {
    if (!snap) return []
    const wanted = ['mean_rep_rom_deg', 'overall_rom_deg', 'max_flexion_deg', 'consistency_score']
    return snap.baseline_comparison.rows
      .filter((r) => wanted.includes(r.metric_name) && r.current_value !== null)
      .map((r) => ({
        metric:
          r.metric_name === 'mean_rep_rom_deg'
            ? 'Avg ROM (°)'
            : r.metric_name === 'overall_rom_deg'
              ? 'Max ROM (°)'
              : r.metric_name === 'max_flexion_deg'
                ? 'Peak Flexion (°)'
                : 'Consistency (/100)',
        Current: r.current_value,
        Baseline: r.baseline_mean,
        Target: r.prescribed_target,
      }))
  }, [snap])

  function exportJson() {
    if (!report) return
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `kneepulse-my-performance-${report.id.slice(0, 8)}.json`
    link.click()
    URL.revokeObjectURL(url)
  }

  if (sessions.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
        <h1 className="text-xl font-bold text-slate-900">
          My Performance — Personalised Knee Performance Report
        </h1>
        <p className="mt-2 text-sm text-slate-500">
          Complete a simulated or recorded rehabilitation session to view your plain-English
          performance interpretation.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Header & Session / Historical Snapshot Controls */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            My Performance — Personalised Knee Performance Report
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Plain-English interpretation of your session metrics, personal baseline comparisons, and
            physiotherapist targets
          </p>
        </div>

        <div className="no-print flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={busy || !activeSessionId}
            onClick={() => void handleRegenerate()}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {busy ? 'Generating…' : 'New Report Snapshot'}
          </button>
          <button
            type="button"
            disabled={!report}
            onClick={exportJson}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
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

      {/* Session & Historical Snapshot Bar */}
      <div className="no-print grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs sm:grid-cols-2">
        <div>
          <label htmlFor="perf-session-select" className="block text-xs font-medium text-slate-500">
            Rehabilitation Session
          </label>
          <select
            id="perf-session-select"
            value={activeSessionId ?? ''}
            onChange={(e) => setSelectedSessionId(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800"
          >
            {sessions.map((s) => (
              <option key={s.id} value={s.id}>
                {formatDateTime(s.started_at)} · {formatExerciseName(s.exercise_type)} ({s.affected_limb})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="perf-history-select" className="block text-xs font-medium text-slate-500">
            Stored Historical Snapshots ({history.length})
          </label>
          <select
            id="perf-history-select"
            value={report?.id ?? ''}
            onChange={(e) => void handleSelectSnapshot(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800"
          >
            {history.length === 0 && <option value="">Current snapshot</option>}
            {history.map((h) => (
              <option key={h.id} value={h.id}>
                {formatDateTime(h.generated_at)} ·{' '}
                {h.overall_score !== null ? `${h.overall_score.toFixed(1)}/100` : 'No score'} ·{' '}
                {h.review_status.replaceAll('_', ' ')}
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {snap && report && (
        <div className="space-y-6">
          {/* A. Overall Performance Summary */}
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-bold text-slate-900">
                  A. Overall Performance Summary
                </h2>
                {snap.overall_summary.is_simulated && (
                  <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">
                    Simulated Session
                  </span>
                )}
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium capitalize text-slate-700">
                  {snap.overall_summary.affected_limb} Knee ·{' '}
                  {formatExerciseName(snap.overall_summary.exercise_type)}
                </span>
              </div>
              <span className="text-xs text-slate-500">
                Session: {formatDateTime(snap.overall_summary.session_date)}
              </span>
            </div>

            <p className="mt-3 rounded-xl bg-brand-50/70 px-4 py-3 text-sm leading-relaxed text-slate-800">
              {snap.overall_summary.plain_english_assessment}
            </p>

            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
                <div className="text-xs text-slate-500">Repetitions</div>
                <div className="mt-1 text-xl font-bold text-slate-900">
                  {snap.overall_summary.total_repetitions}
                </div>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
                <div className="text-xs text-slate-500">Average ROM</div>
                <div className="mt-1 text-xl font-bold text-slate-900">
                  {formatDeg(snap.overall_summary.average_rom_deg)}
                </div>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
                <div className="text-xs text-slate-500">Maximum ROM</div>
                <div className="mt-1 text-xl font-bold text-brand-700">
                  {formatDeg(snap.overall_summary.max_measured_rom_deg)}
                </div>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
                <div className="text-xs text-slate-500">Session Duration</div>
                <div className="mt-1 text-xl font-bold text-slate-900">
                  {snap.overall_summary.duration_s.toFixed(1)}s
                </div>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
                <div className="text-xs text-slate-500">Data Quality</div>
                <div className="mt-1 text-xl font-bold capitalize text-slate-900">
                  {report.data_quality_status}
                </div>
              </div>
            </div>
          </section>

          <PerformanceScoreCard score={snap.performance_score} />

          {/* B. Personal Baseline & Target Comparison */}
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  B. Personal Baseline &amp; Target Comparison
                </h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  {snap.baseline_comparison.baseline_note}
                </p>
              </div>
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                  snap.baseline_comparison.status === 'established'
                    ? 'bg-emerald-100 text-emerald-800'
                    : 'bg-amber-100 text-amber-800'
                }`}
              >
                Baseline: {snap.baseline_comparison.status.replaceAll('_', ' ')} (
                {snap.baseline_comparison.included_session_count}/
                {snap.baseline_comparison.min_sessions_required} comparable sessions)
              </span>
            </div>

            {chartRows.length > 0 && (
              <div className="mt-4 h-64 w-full">
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={chartRows}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="metric" fontSize={11} />
                    <YAxis fontSize={11} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="Current" fill="#1764e8" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Baseline" fill="#64748b" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Target" fill="#0f766e" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}

            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-3 font-medium">Measurement</th>
                    <th className="py-2 pr-3 font-medium">Current</th>
                    <th className="py-2 pr-3 font-medium">Baseline Mean (±SD)</th>
                    <th className="py-2 pr-3 font-medium">Prescribed Target</th>
                    <th className="py-2 pr-3 font-medium">Diff vs Baseline</th>
                    <th className="py-2 pr-3 font-medium">Status</th>
                    <th className="py-2 font-medium">Plain-English Meaning</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {snap.baseline_comparison.rows.map((row) => (
                    <tr key={row.metric_name} className="align-top">
                      <td className="py-2.5 pr-3 font-medium text-slate-900">{row.label}</td>
                      <td className="py-2.5 pr-3 font-semibold tabular-nums text-slate-900">
                        {fmtCell(row.current_value, row.unit)}
                      </td>
                      <td className="py-2.5 pr-3 tabular-nums text-slate-600">
                        {row.baseline_mean !== null
                          ? `${fmtCell(row.baseline_mean, row.unit)} (±${row.baseline_std?.toFixed(1) ?? '0'})`
                          : 'Building'}
                      </td>
                      <td className="py-2.5 pr-3 text-teal-800">
                        {row.target_range_label ?? '—'}
                      </td>
                      <td className="py-2.5 pr-3 tabular-nums text-slate-700">
                        {row.abs_diff_baseline !== null
                          ? `${row.abs_diff_baseline >= 0 ? '+' : ''}${row.abs_diff_baseline.toFixed(1)}${
                              row.pct_diff_baseline !== null
                                ? ` (${row.pct_diff_baseline >= 0 ? '+' : ''}${row.pct_diff_baseline}%)`
                                : ''
                            }`
                          : '—'}
                      </td>
                      <td className="py-2.5 pr-3">
                        <span
                          className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                            STATUS_PILL[row.status] ?? 'bg-slate-100 text-slate-700'
                          }`}
                        >
                          {STATUS_LABEL[row.status] ?? row.status}
                        </span>
                      </td>
                      <td className="py-2.5 text-slate-700">{row.plain_english}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* C. Movement Analysis */}
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
            <h2 className="text-base font-bold text-slate-900">C. Detailed Movement Analysis</h2>
            <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 text-xs">
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-4">
                <div className="font-semibold text-slate-800">Range of Motion (ROM)</div>
                <p className="mt-1 text-slate-600">
                  Average: {formatDeg(snap.movement_analysis.rom.average_rom_deg)} · Maximum:{' '}
                  {formatDeg(snap.movement_analysis.rom.max_rom_deg)} · Peak Flexion:{' '}
                  {formatDeg(snap.movement_analysis.rom.max_flexion_deg)} · Min Extension:{' '}
                  {formatDeg(snap.movement_analysis.rom.min_extension_deg)}
                </p>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-4">
                <div className="font-semibold text-slate-800">Speed &amp; Tempo</div>
                <p className="mt-1 text-slate-600">
                  Extension: {snap.movement_analysis.movement_speed.mean_extension_speed_dps ?? '—'}°/s ·
                  Flexion: {snap.movement_analysis.movement_speed.mean_flexion_speed_dps ?? '—'}°/s ·
                  Tempo: {snap.movement_analysis.tempo_consistency.mean_rep_duration_s ?? '—'}s/rep
                </p>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-4">
                <div className="font-semibold text-slate-800">Phase &amp; Signal Quality</div>
                <p className="mt-1 text-slate-600">
                  {snap.movement_analysis.phase_analysis.summary} Dropped:{' '}
                  {snap.movement_analysis.data_quality.dropped_pct}% ({snap.movement_analysis.data_quality.estimated_fs_hz} Hz)
                </p>
              </div>
            </div>
          </section>

          {/* D. What Went Well & E. Areas Requiring Attention */}
          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border border-emerald-200 bg-white p-6 shadow-2xs">
              <h2 className="text-base font-bold text-emerald-900">D. What Went Well</h2>
              {snap.what_went_well.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">
                  Keep building complete repetitions with steady signal quality to highlight strengths.
                </p>
              ) : (
                <ul className="mt-3 space-y-2.5">
                  {snap.what_went_well.map((w, idx) => (
                    <li
                      key={`${w.rule_id}-${idx}`}
                      className="rounded-xl border border-emerald-100 bg-emerald-50/70 p-3 text-xs text-emerald-950"
                    >
                      <div className="font-semibold">{w.title}</div>
                      <p className="mt-0.5 text-emerald-900">{w.statement}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="rounded-2xl border border-amber-200 bg-white p-6 shadow-2xs">
              <h2 className="text-base font-bold text-amber-950">E. Areas Requiring Attention</h2>
              {snap.areas_requiring_attention.length === 0 ? (
                <p className="mt-2 text-xs text-emerald-700">
                  No measurements fell outside prescribed targets or deviated markedly from your personal baseline.
                </p>
              ) : (
                <ul className="mt-3 space-y-2.5">
                  {snap.areas_requiring_attention.map((a, idx) => (
                    <li
                      key={`${a.rule_id}-${idx}`}
                      className="rounded-xl border border-amber-100 bg-amber-50/70 p-3 text-xs text-amber-950"
                    >
                      <div className="flex items-center justify-between gap-2 font-semibold">
                        <span>{a.title}</span>
                        {a.status && (
                          <span className="rounded-full bg-white px-2 py-0.5 text-[10px] text-amber-800">
                            {STATUS_LABEL[a.status] ?? a.status}
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 text-amber-900">{a.statement}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          {/* F. AI-Generated Insights */}
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-slate-900">F. AI-Generated Insights</h2>
              <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700">
                Automated Analytical Output (Non-Diagnostic)
              </span>
            </div>

            <div className="mt-4 grid gap-4 md:grid-cols-2">
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-4 text-xs">
                <div className="font-semibold text-slate-900">Anomaly Detection</div>
                <p className="mt-1 text-slate-600">{snap.ai_insights.anomaly_detection.explanation}</p>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-4 text-xs">
                <div className="font-semibold text-slate-900">
                  Movement Execution Classification (Synthetic Reference Model)
                </div>
                <p className="mt-1 text-slate-600">
                  {snap.ai_insights.movement_classification?.explanation ??
                    'Classification unavailable for this session.'}
                </p>
              </div>
            </div>

            {snap.ai_insights.experimental_prediction.available && (
              <div className="mt-4 rounded-xl border border-violet-200 bg-violet-50/70 p-4 text-xs text-violet-950">
                <div className="font-semibold">
                  Experimental Next-Session Prediction (validation_status: experimental)
                </div>
                <p className="mt-1">{snap.ai_insights.experimental_prediction.note}</p>
              </div>
            )}
          </section>

          {/* G. Recommended Next Steps & Clinician Notes */}
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
            <h2 className="text-base font-bold text-slate-900">
              G. Recommended Next Steps &amp; Physiotherapist Discussion
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-slate-700">
              {snap.recommended_next_steps.plan_guidance}
            </p>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-slate-700">
              {snap.recommended_next_steps.discussion_topics.map((topic, idx) => (
                <li key={idx}>{topic}</li>
              ))}
            </ul>
            <p className="mt-3 text-xs font-medium text-slate-600">
              {snap.recommended_next_steps.safety_note}
            </p>

            {report.clinician_notes && (
              <div className="mt-4 rounded-xl border border-teal-200 bg-teal-50 p-4 text-xs text-teal-950">
                <div className="flex items-center justify-between font-semibold">
                  <span>Physiotherapist Comment ({report.review_status.replaceAll('_', ' ')})</span>
                  <span className="rounded-full bg-white px-2 py-0.5 text-[10px] text-teal-800">
                    Clinician-Entered
                  </span>
                </div>
                <p className="mt-1">{report.clinician_notes}</p>
              </div>
            )}

            <p className="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
              {snap.clinical_safety_disclaimer}
            </p>
          </section>
        </div>
      )}
    </div>
  )
}
