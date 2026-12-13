import {
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { PatientBaseline } from '../lib/api'
import type { RecoveryTrendPoint } from '../lib/metrics'

interface RecoveryTrendChartProps {
  points: RecoveryTrendPoint[]
  baseline: PatientBaseline | null
}

export function RecoveryTrendChart({ points, baseline }: RecoveryTrendChartProps) {
  const baselineRom = baseline?.is_established
    ? baseline.features['overall_rom_deg']?.median
    : undefined
  const hasSymptoms = points.some((p) => p.painScore !== null || p.stiffnessScore !== null)

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Recovery &amp; Consistency Trend</h2>
          <p className="text-xs text-slate-500">
            Chronological knee range-of-motion (deg) and movement consistency across processed sessions
          </p>
        </div>
        {baselineRom !== undefined && (
          <span className="rounded-full bg-brand-50 px-2.5 py-1 text-xs font-medium text-brand-700">
            Baseline Median: {baselineRom.toFixed(1)}°
          </span>
        )}
      </div>

      {points.length === 0 ? (
        <div className="flex h-64 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50 text-sm text-slate-500">
          No processed sessions available yet. Process a session to view recovery trends.
        </div>
      ) : (
        <div className="space-y-5">
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="sessionLabel" tick={{ fontSize: 11, fill: '#64748b' }} />
                <YAxis
                  yAxisId="rom"
                  domain={[0, 140]}
                  tick={{ fontSize: 11, fill: '#64748b' }}
                  unit="°"
                />
                <YAxis
                  yAxisId="score"
                  orientation="right"
                  domain={[0, 100]}
                  tick={{ fontSize: 11, fill: '#64748b' }}
                />
                <Tooltip
                  formatter={(value, name) => {
                    const num = typeof value === 'number' ? value.toFixed(1) : String(value ?? '')
                    return name === 'Overall ROM' ? [`${num}°`, name] : [`${num}`, String(name)]
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                {baselineRom !== undefined && (
                  <ReferenceLine
                    yAxisId="rom"
                    y={baselineRom}
                    stroke="#6366f1"
                    strokeDasharray="4 4"
                    label={{ value: 'Baseline', position: 'insideTopRight', fontSize: 11, fill: '#4f46e5' }}
                  />
                )}
                <Line
                  yAxisId="rom"
                  type="monotone"
                  dataKey="overallRom"
                  name="Overall ROM"
                  stroke="#1764e8"
                  strokeWidth={2.5}
                  dot={{ r: 4 }}
                />
                <Line
                  yAxisId="score"
                  type="monotone"
                  dataKey="consistency"
                  name="Consistency (0-100)"
                  stroke="#10b981"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>

          {hasSymptoms && (
            <div>
              <h3 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">
                Self-Reported Symptoms (0–10)
              </h3>
              <div className="h-36 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={points} margin={{ top: 4, right: 12, bottom: 0, left: -12 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="sessionLabel" tick={{ fontSize: 11, fill: '#64748b' }} />
                    <YAxis domain={[0, 10]} tick={{ fontSize: 11, fill: '#64748b' }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: '11px' }} />
                    <Line
                      type="monotone"
                      dataKey="painScore"
                      name="Pain (0-10)"
                      stroke="#e11d48"
                      strokeWidth={2}
                      connectNulls
                    />
                    <Line
                      type="monotone"
                      dataKey="stiffnessScore"
                      name="Stiffness (0-10)"
                      stroke="#d97706"
                      strokeWidth={2}
                      connectNulls
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
