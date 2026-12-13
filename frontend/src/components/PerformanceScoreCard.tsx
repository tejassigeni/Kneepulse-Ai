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
          Process this session with sufficient repetitions to generate an explainable 0–100
          movement-execution score.
        </p>
      </div>
    )
  }

  const computed = score.status === 'computed' && score.overall_score !== null
  const badgeTone = !computed
    ? 'bg-slate-100 text-slate-600'
    : score.overall_score! >= 85
      ? 'bg-emerald-100 text-emerald-800'
      : score.overall_score! >= 70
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
            {score.category_label && (
              <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${badgeTone}`}>
                {score.category_label}
              </span>
            )}
            {score.config_version && (
              <span className="rounded-full bg-slate-100 px-2 py-0.5 font-mono text-[10px] text-slate-600">
                {score.config_version}
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-500">{score.formula_summary}</p>
          {score.category_description && (
            <p className="mt-0.5 text-xs text-slate-600">{score.category_description}</p>
          )}
        </div>

        <div className={`rounded-xl px-3.5 py-2 text-right ${badgeTone}`}>
          <div className="text-[11px] font-medium uppercase tracking-wide">Target Adherence Score</div>
          <div className="text-2xl font-bold tabular-nums">
            {computed ? `${score.overall_score!.toFixed(1)} / 100` : 'Unavailable'}
          </div>
        </div>
      </div>

      {computed && score.components.length > 0 && (
        <div className={`mt-4 grid gap-3 ${compact ? 'sm:grid-cols-2' : 'md:grid-cols-2'}`}>
          {score.components.map((comp) => {
            const avail = comp.available !== false && comp.score_0_100 !== null
            return (
              <div key={comp.name} className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-slate-800">
                    {comp.label}{' '}
                    <span className="font-normal text-slate-500">
                      ({Math.round(comp.weight * 100)}%)
                    </span>
                  </span>
                  <span className="text-xs font-bold tabular-nums text-slate-900">
                    {avail && comp.score_0_100 !== null && comp.weighted_points !== null
                      ? `${comp.score_0_100.toFixed(1)}/100 (${comp.weighted_points.toFixed(1)} pts)`
                      : 'Unavailable'}
                  </span>
                </div>
                <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className={`h-full rounded-full transition-all ${
                      avail ? 'bg-brand-600' : 'bg-slate-300'
                    }`}
                    style={{
                      width: `${avail && comp.score_0_100 !== null ? Math.max(0, Math.min(100, comp.score_0_100)) : 0}%`,
                    }}
                  />
                </div>
                <div className="mt-2 flex flex-wrap justify-between gap-1 text-[11px] text-slate-600">
                  <span>Measured: {comp.measured_summary}</span>
                  <span>Target: {comp.target_summary}</span>
                </div>
                {!compact && <p className="mt-1 text-[11px] text-slate-500">{comp.explanation}</p>}
              </div>
            )
          })}
        </div>
      )}

      <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-800">
        {score.disclaimer}
      </p>
    </div>
  )
}
