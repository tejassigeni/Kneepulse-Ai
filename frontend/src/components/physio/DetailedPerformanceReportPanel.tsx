import { useEffect, useState, type FormEvent } from 'react'
import { PerformanceScoreCard } from '../PerformanceScoreCard'
import {
  ApiError,
  reportsApi,
  type PerformanceReport,
  type PerformanceReportListItem,
  type RehabilitationSession,
} from '../../lib/api'
import { formatDateTime, formatExerciseName } from '../../lib/metrics'

export function DetailedPerformanceReportPanel({
  patientId,
  sessions,
}: {
  patientId: string
  sessions: RehabilitationSession[]
}) {
  const [selectedSessionId, setSelectedSessionId] = useState<string>(sessions[0]?.id ?? '')
  const activeSessionId =
    selectedSessionId && sessions.some((s) => s.id === selectedSessionId)
      ? selectedSessionId
      : (sessions[0]?.id ?? '')

  const [report, setReport] = useState<PerformanceReport | null>(null)
  const [history, setHistory] = useState<PerformanceReportListItem[]>([])
  const [reviewStatus, setReviewStatus] =
    useState<PerformanceReport['review_status']>('reviewed')
  const [clinicianNotes, setClinicianNotes] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    reportsApi
      .listForPatient(patientId, 50, 0)
      .then((res) => {
        if (!cancelled) setHistory(res.items)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [patientId])

  useEffect(() => {
    if (!activeSessionId) return
    let cancelled = false
    reportsApi
      .getForSession(activeSessionId)
      .then((rep) => {
        if (!cancelled) {
          setReport(rep)
          setReviewStatus(rep.review_status === 'unreviewed' ? 'reviewed' : rep.review_status)
          setClinicianNotes(rep.clinician_notes ?? '')
          setError(null)
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof ApiError || err instanceof Error ? err.message : 'Unable to load detailed report.')
        }
      })
    return () => {
      cancelled = true
    }
  }, [activeSessionId])

  async function handleSaveReview(e: FormEvent) {
    e.preventDefault()
    if (!report) return
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const updated = await reportsApi.review(report.id, {
        review_status: reviewStatus,
        clinician_notes: clinicianNotes,
      })
      setReport(updated)
      setMessage('Clinician review & comments saved.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save review.')
    } finally {
      setBusy(false)
    }
  }

  async function handleRegenerate() {
    if (!activeSessionId) return
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const rep = await reportsApi.generateForSession(activeSessionId)
      setReport(rep)
      const res = await reportsApi.listForPatient(patientId, 50, 0)
      setHistory(res.items)
      setMessage('Generated fresh immutable report snapshot.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to generate snapshot.')
    } finally {
      setBusy(false)
    }
  }

  if (sessions.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-xs text-slate-500">
        No rehabilitation sessions available for this patient yet.
      </div>
    )
  }

  const snap = report?.report_snapshot

  return (
    <div className="space-y-6">
      <div className="no-print flex flex-wrap items-end justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
        <div className="flex flex-wrap gap-3">
          <div>
            <label htmlFor="pt-report-ses" className="block text-xs font-medium text-slate-500">
              Session
            </label>
            <select
              id="pt-report-ses"
              value={activeSessionId}
              onChange={(e) => setSelectedSessionId(e.target.value)}
              className="mt-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs"
            >
              {sessions.map((s) => (
                <option key={s.id} value={s.id}>
                  {formatDateTime(s.started_at)} · {formatExerciseName(s.exercise_type)} ({s.affected_limb})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="pt-report-hist" className="block text-xs font-medium text-slate-500">
              Historical Snapshots ({history.length})
            </label>
            <select
              id="pt-report-hist"
              value={report?.id ?? ''}
              onChange={(e) => {
                void reportsApi.getById(e.target.value).then((rep) => {
                  setReport(rep)
                  setClinicianNotes(rep.clinician_notes ?? '')
                })
              }}
              className="mt-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs"
            >
              {history.map((h) => (
                <option key={h.id} value={h.id}>
                  {formatDateTime(h.generated_at)} · {h.review_status}
                </option>
              ))}
            </select>
          </div>
        </div>

        <button
          type="button"
          disabled={busy || !activeSessionId}
          onClick={() => void handleRegenerate()}
          className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
        >
          Regenerate Snapshot
        </button>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-800">
          {error}
        </div>
      )}
      {message && (
        <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-800">
          {message}
        </div>
      )}

      {snap && report && (
        <div className="space-y-6">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-slate-900">
                Patient Assessment &amp; Snapshot Metadata
              </h3>
              <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700">
                AI-Generated Automated Report
              </span>
            </div>
            <p className="mt-2 text-xs text-slate-700">{snap.overall_summary.plain_english_assessment}</p>
            <div className="mt-3 grid gap-2 font-mono text-[11px] text-slate-600 sm:grid-cols-4">
              <div>Report v{report.report_version}</div>
              <div>Score cfg: {report.scoring_config_version}</div>
              <div>Baseline: {report.baseline_version}</div>
              <div>Targets: {report.target_config_version}</div>
            </div>
          </div>

          <PerformanceScoreCard score={snap.performance_score} />

          {/* Detailed Baseline Stats & Excluded Sessions */}
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
            <h3 className="text-sm font-bold text-slate-900">
              Comparable Baseline Statistics &amp; Quality Audit
            </h3>
            <p className="mt-1 text-xs text-slate-600">
              Status: <strong>{snap.baseline_comparison.status}</strong> · Included{' '}
              {snap.baseline_comparison.included_session_count} /{' '}
              {snap.baseline_comparison.comparable_candidates} comparable sessions
            </p>
            {snap.baseline_comparison.excluded_sessions.length > 0 && (
              <div className="mt-2 rounded-xl bg-slate-50 p-3 text-[11px] text-slate-600">
                <span className="font-semibold text-slate-800">Excluded sessions:</span>{' '}
                {snap.baseline_comparison.excluded_sessions
                  .map((e) => `${e.session_id.slice(0, 8)} (${e.reason})`)
                  .join('; ')}
              </div>
            )}
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-1.5 pr-3">Metric</th>
                    <th className="py-1.5 pr-3">Current</th>
                    <th className="py-1.5 pr-3">Baseline Mean</th>
                    <th className="py-1.5 pr-3">SD / MAD</th>
                    <th className="py-1.5 pr-3">Target</th>
                    <th className="py-1.5 pr-3">Rule ID</th>
                    <th className="py-1.5">Plain-English</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {snap.baseline_comparison.rows.map((r) => (
                    <tr key={r.metric_name}>
                      <td className="py-2 pr-3 font-medium text-slate-900">{r.label}</td>
                      <td className="py-2 pr-3 tabular-nums">{r.current_value ?? '—'}</td>
                      <td className="py-2 pr-3 tabular-nums">{r.baseline_mean ?? '—'}</td>
                      <td className="py-2 pr-3 tabular-nums">
                        {r.baseline_std ?? '—'} / {r.baseline_mad ?? '—'}
                      </td>
                      <td className="py-2 pr-3">{r.target_range_label ?? '—'}</td>
                      <td className="py-2 pr-3 font-mono text-[10px] text-slate-500">{r.rule_id}</td>
                      <td className="py-2 text-slate-700">{r.plain_english}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* AI Evidence & Clinician Review Form */}
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs text-xs">
              <h3 className="text-sm font-bold text-slate-900">AI Model Findings &amp; Data Quality</h3>
              <p className="mt-2 text-slate-700">
                <strong>Data Quality:</strong> {snap.movement_analysis.data_quality.status} (
                {snap.movement_analysis.data_quality.dropped_pct}% dropped,{' '}
                {snap.movement_analysis.data_quality.estimated_fs_hz} Hz)
              </p>
              <p className="mt-2 text-slate-700">
                <strong>Classification:</strong>{' '}
                {snap.ai_insights.movement_classification?.explanation ?? 'Unavailable'}
              </p>
              <p className="mt-2 text-slate-700">
                <strong>Anomalies ({snap.ai_insights.anomaly_detection.anomalies_count}):</strong>{' '}
                {snap.ai_insights.anomaly_detection.explanation}
              </p>
              <div className="mt-2 font-mono text-[11px] text-slate-500">
                Rules triggered: {snap.interpretation_rules_triggered.length}
              </div>
            </div>

            <form
              onSubmit={(e) => void handleSaveReview(e)}
              className="rounded-2xl border border-teal-200 bg-teal-50/40 p-5 shadow-2xs"
            >
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-slate-900">Clinician Review &amp; Notes</h3>
                <span className="rounded-full bg-teal-100 px-2.5 py-0.5 text-[10px] font-semibold text-teal-800">
                  Clinician-Entered Information
                </span>
              </div>

              <div className="mt-3 space-y-3">
                <div>
                  <label htmlFor="pt-review-status" className="block text-xs font-medium text-slate-700">
                    Review Status
                  </label>
                  <select
                    id="pt-review-status"
                    value={reviewStatus}
                    onChange={(e) =>
                      setReviewStatus(e.target.value as PerformanceReport['review_status'])
                    }
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs"
                  >
                    <option value="unreviewed">Unreviewed</option>
                    <option value="reviewed">Reviewed</option>
                    <option value="needs_follow_up">Needs Follow-Up</option>
                  </select>
                </div>

                <div>
                  <label htmlFor="pt-review-notes" className="block text-xs font-medium text-slate-700">
                    Physiotherapist Comments
                  </label>
                  <textarea
                    id="pt-review-notes"
                    rows={3}
                    value={clinicianNotes}
                    onChange={(e) => setClinicianNotes(e.target.value)}
                    placeholder="Add clinician notes for the patient report…"
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs"
                  />
                </div>

                <button
                  type="submit"
                  disabled={busy}
                  className="rounded-lg bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
                >
                  Save Clinician Review
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
