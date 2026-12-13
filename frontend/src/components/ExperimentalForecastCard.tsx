import type { PredictionResult } from '../lib/api'
import { formatDateTime } from '../lib/metrics'

interface ExperimentalForecastCardProps {
  predictions: PredictionResult[]
  onGenerate: () => Promise<void>
  busyAction: string | null
  processedSessionCount: number
}

const METRIC_LABELS: Record<string, string> = {
  next_session_overall_rom_deg: 'Next-Session Range of Motion',
  next_session_consistency_score: 'Next-Session Consistency',
}

export function ExperimentalForecastCard({
  predictions,
  onGenerate,
  busyAction,
  processedSessionCount,
}: ExperimentalForecastCardProps) {
  // Show the latest prediction per metric
  const latestByMetric = new Map<string, PredictionResult>()
  for (const p of predictions) {
    if (!latestByMetric.has(p.predicted_metric)) {
      latestByMetric.set(p.predicted_metric, p)
    }
  }
  const latestList = Array.from(latestByMetric.values())
  const disclaimer =
    (latestList[0]?.input_summary?.['experimental_disclaimer'] as string | undefined) ??
    'Experimental ML forecast based on limited historical data. Not clinically validated.'

  return (
    <section className="flex flex-col justify-between rounded-2xl border border-violet-200 bg-white p-6 shadow-2xs">
      <div>
        <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
          <div>
            <span className="inline-block rounded-full bg-violet-100 px-2.5 py-0.5 text-[11px] font-semibold tracking-wide text-violet-800 uppercase">
              Experimental · Not Clinically Validated
            </span>
            <h2 className="mt-1.5 text-base font-semibold text-slate-900">
              Next-Session Outlook
            </h2>
          </div>
          <button
            type="button"
            onClick={() => void onGenerate()}
            disabled={busyAction !== null || processedSessionCount < 3}
            title={
              processedSessionCount < 3
                ? 'Requires at least 3 processed sessions'
                : 'Generate experimental next-session forecast'
            }
            className="rounded-lg bg-violet-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-violet-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busyAction === 'generate-predictions' ? 'Generating…' : 'Generate Forecast'}
          </button>
        </div>

        {latestList.length === 0 ? (
          <div className="rounded-xl border border-dashed border-violet-200 bg-violet-50/40 p-4 text-sm text-slate-600">
            {processedSessionCount < 3
              ? `At least 3 processed sessions are required (${processedSessionCount}/3 ready).`
              : 'No experimental forecast generated yet. Click "Generate Forecast" to run.'}
          </div>
        ) : (
          <div className="space-y-3">
            {latestList.map((pred) => (
              <div
                key={pred.id}
                className="rounded-xl border border-slate-200 bg-slate-50/80 p-3.5"
              >
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span>{METRIC_LABELS[pred.predicted_metric] ?? pred.predicted_metric}</span>
                  <span>{pred.model_version}</span>
                </div>
                <div className="mt-1 flex items-baseline gap-2">
                  <span className="text-xl font-bold text-slate-900">
                    {pred.predicted_value.toFixed(1)}
                    {pred.unit === 'deg' ? '°' : ''}
                  </span>
                  {pred.confidence_interval_low !== null && pred.confidence_interval_high !== null && (
                    <span className="text-xs text-slate-500">
                      90% interval: {pred.confidence_interval_low.toFixed(1)}–
                      {pred.confidence_interval_high.toFixed(1)}
                      {pred.unit === 'deg' ? '°' : ''}
                    </span>
                  )}
                </div>
                <div className="mt-1 text-[11px] text-slate-400">
                  Generated {formatDateTime(pred.generated_at)}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <p className="mt-4 rounded-lg bg-amber-50 px-3 py-2 text-[11px] leading-relaxed text-amber-800">
        {disclaimer}
      </p>
    </section>
  )
}
