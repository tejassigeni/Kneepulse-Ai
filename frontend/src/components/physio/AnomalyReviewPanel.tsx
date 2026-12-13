import { useState } from 'react'
import type { AnomalyEvent } from '../../lib/api'
import { formatDateTime } from '../../lib/metrics'

interface AnomalyReviewPanelProps {
  anomalies: AnomalyEvent[]
  busyAction: string | null
  onReview: (anomalyId: string, reviewStatus: AnomalyEvent['review_status']) => Promise<void>
}

const SEVERITY_BADGE: Record<AnomalyEvent['severity'], string> = {
  low: 'bg-sky-100 text-sky-800',
  medium: 'bg-amber-100 text-amber-800',
  high: 'bg-orange-100 text-orange-800',
  critical: 'bg-rose-100 text-rose-800',
}

const REVIEW_BADGE: Record<AnomalyEvent['review_status'], string> = {
  unreviewed: 'bg-rose-100 text-rose-800',
  acknowledged: 'bg-amber-100 text-amber-800',
  confirmed: 'bg-teal-100 text-teal-800',
  dismissed: 'bg-slate-200 text-slate-700',
}

export function AnomalyReviewPanel({
  anomalies,
  busyAction,
  onReview,
}: AnomalyReviewPanelProps) {
  const [statusFilter, setStatusFilter] = useState<'all' | AnomalyEvent['review_status']>('all')

  const filtered =
    statusFilter === 'all'
      ? anomalies
      : anomalies.filter((a) => a.review_status === statusFilter)

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Anomaly Reports &amp; Triage</h2>
          <p className="text-xs text-slate-500">
            Review automated movement deviations detected against the patient&apos;s baseline
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {(['all', 'unreviewed', 'acknowledged', 'confirmed', 'dismissed'] as const).map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`rounded-full px-2.5 py-1 text-xs font-medium capitalize ${
                statusFilter === st
                  ? 'bg-teal-700 text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-6 text-center text-sm text-slate-500">
          No anomaly events match the selected filter.
        </div>
      ) : (
        <ul className="space-y-3">
          {filtered.map((a) => (
            <li
              key={a.id}
              className="rounded-xl border border-slate-200 bg-slate-50/70 p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase ${SEVERITY_BADGE[a.severity]}`}
                  >
                    {a.severity}
                  </span>
                  <span className="font-semibold text-slate-900">{a.anomaly_type}</span>
                  <span className="text-xs text-slate-500">Score {a.detection_score.toFixed(2)}</span>
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${REVIEW_BADGE[a.review_status]}`}
                >
                  {a.review_status}
                </span>
              </div>

              <pre className="mt-2 overflow-x-auto rounded-lg bg-white p-2.5 text-[11px] text-slate-700 ring-1 ring-slate-200">
                {JSON.stringify(a.supporting_evidence)}
              </pre>

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs text-slate-500">
                  Baseline {a.baseline_version} · Model {a.model_version} ·{' '}
                  {formatDateTime(a.event_timestamp)}
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={busyAction !== null || a.review_status === 'acknowledged'}
                    onClick={() => void onReview(a.id, 'acknowledged')}
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-40"
                  >
                    Acknowledge
                  </button>
                  <button
                    type="button"
                    disabled={busyAction !== null || a.review_status === 'confirmed'}
                    onClick={() => void onReview(a.id, 'confirmed')}
                    className="rounded-lg bg-teal-700 px-2.5 py-1 text-xs font-medium text-white hover:bg-teal-800 disabled:opacity-40"
                  >
                    Confirm
                  </button>
                  <button
                    type="button"
                    disabled={busyAction !== null || a.review_status === 'dismissed'}
                    onClick={() => void onReview(a.id, 'dismissed')}
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100 disabled:opacity-40"
                  >
                    Dismiss
                  </button>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
