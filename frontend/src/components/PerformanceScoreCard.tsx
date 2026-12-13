import type { ExercisePerformanceScore } from '../lib/api'

export function PerformanceScoreCard({
  score,
  compact = false,
}: {
  score: ExercisePerformanceScore | null | undefined
  compact?: boolean
}) {
  if (!score) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
        <h3 className="text-sm font-semibold text-slate-900">Exercise Performance Score</h3>
        <p className="mt-1 text-xs text-slate-500">
          Process this session with an exercise target configuration to generate an explainable
          0–100 movement-execution score.
        </p>
      </div>
    )
  }

  const computed = score.status === 'computed' && score.overall_score !== null
  const badgeTone = !computed
    ? 'bg-slate-100 text-slate-600'
    : score.overall_score! >= 80
      ? 'bg-emerald-100 text-emerald-800'
      : score.overall_score! >= 60
        ? 'bg-amber-100 text-amber-800'
        : 'bg-rose-100 text-rose-800'

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-slate-900">
              Explainable Exercise-Performance Score
            </h3>
            <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-medium text-indigo-700">
              Automated Execution Metric
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-500">{score.formula_summary}</p>
        </div>

        <div className={`rounded-xl px-3.5 py-2 text-right ${badgeTone}`}>
          <div className="text-[11px] font-medium uppercase tracking-wide">Score</div>
          <div className="text-2xl font-bold tabular-nums">
            {computed ? `${score.overall_score!.toFixed(1)} / 100` : 'N/A'}
          </div>
        </div>
      </div>

      {computed && score.components.length > 0 && (
        <div className={`mt-4 grid gap-3 ${compact ? 'sm:grid-cols-2' : 'md:grid-cols-2'}`}>
          {score.components.map((comp) => (
            <div key={comp.name} className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-slate-800">
                  {comp.label}{' '}
                  <span className="font-normal text-slate-500">
                    ({Math.round(comp.weight * 100)}%)
                  </span>
                </span>
                <span className="text-xs font-bold tabular-nums text-slate-900">
                  {comp.score_0_100.toFixed(1)}/100 ({comp.weighted_points.toFixed(1)} pts)
                </span>
              </div>
              <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-200">
                <div
                  className="h-full rounded-full bg-brand-600 transition-all"
                  style={{ width: `${Math.max(0, Math.min(100, comp.score_0_100))}%` }}
                />
              </div>
              <div className="mt-2 flex flex-wrap justify-between gap-1 text-[11px] text-slate-600">
                <span>Measured: {comp.measured_summary}</span>
                <span>Target: {comp.target_summary}</span>
              </div>
              {!compact && <p className="mt-1 text-[11px] text-slate-500">{comp.explanation}</p>}
            </div>
          ))}
        </div>
      )}

      <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-800">
        {score.disclaimer}
      </p>
    </div>
  )
}
