import type { AnomalyEvent } from '../lib/api'
import { formatDateTime } from '../lib/metrics'

interface MovementAlertsPanelProps {
  anomalies: AnomalyEvent[]
  title?: string
}

const TYPE_LABELS: Record<string, string> = {
  rom_drop: 'Range of Motion Drop',
  consistency_degradation: 'Movement Consistency Change',
  speed_timing_deviation: 'Speed / Timing Deviation',
  pause_interruption_spike: 'Pauses or Partial Repetitions',
  multivariate_pattern_shift: 'Multivariate Pattern Shift',
}

const SEVERITY_STYLES: Record<AnomalyEvent['severity'], string> = {
  low: 'bg-sky-100 text-sky-800',
  medium: 'bg-amber-100 text-amber-800',
  high: 'bg-orange-100 text-orange-800',
  critical: 'bg-rose-100 text-rose-800',
}

function summarizeEvidence(evidence: Record<string, unknown>): string {
  const parts: string[] = []
  if (typeof evidence['baseline_median_deg'] === 'number' && typeof evidence['observed_deg'] === 'number') {
    parts.push(
      `Observed ${evidence['observed_deg'].toFixed(1)}° vs baseline ${evidence['baseline_median_deg'].toFixed(1)}°`,
    )
  }
  if (typeof evidence['observed_consistency'] === 'number') {
    parts.push(`Consistency ${evidence['observed_consistency'].toFixed(1)}`)
  }
  if (typeof evidence['observed_pause_count'] === 'number' && evidence['observed_pause_count'] > 0) {
    parts.push(`Pauses: ${evidence['observed_pause_count']}`)
  }
  if (typeof evidence['observed_partial_rep_count'] === 'number' && evidence['observed_partial_rep_count'] > 0) {
    parts.push(`Partial reps: ${evidence['observed_partial_rep_count']}`)
  }
  return parts.length > 0 ? parts.join(' · ') : 'Deviation detected against personal baseline'
}

export function MovementAlertsPanel({
  anomalies,
  title = 'Movement Deviation Alerts',
}: MovementAlertsPanelProps) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-900">{title}</h2>
          <p className="text-xs text-slate-500">
            Automated deviations relative to your personal movement baseline (informational, non-diagnostic)
          </p>
        </div>
        <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
          {anomalies.length}
        </span>
      </div>

      {anomalies.length === 0 ? (
        <div className="rounded-xl border border-dashed border-emerald-200 bg-emerald-50/50 p-4 text-sm text-emerald-800">
          No movement deviations flagged for the selected scope.
        </div>
      ) : (
        <ul className="space-y-3">
          {anomalies.map((a) => (
            <li
              key={a.id}
              className="rounded-xl border border-slate-200 bg-slate-50/70 p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase ${SEVERITY_STYLES[a.severity]}`}
                  >
                    {a.severity}
                  </span>
                  <span className="font-semibold text-slate-900">
                    {TYPE_LABELS[a.anomaly_type] ?? a.anomaly_type}
                  </span>
                </div>
                <span className="rounded-full bg-white px-2.5 py-0.5 text-xs font-medium text-slate-600 ring-1 ring-slate-200">
                  {a.review_status}
                </span>
              </div>
              <p className="mt-1.5 text-sm text-slate-700">
                {summarizeEvidence(a.supporting_evidence)}
              </p>
              <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-500">
                <span>Score: {a.detection_score.toFixed(2)}</span>
                <span>Baseline: {a.baseline_version}</span>
                <span>{formatDateTime(a.event_timestamp)}</span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
