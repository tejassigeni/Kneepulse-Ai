import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { formatDeg, type ParsedSessionMetrics } from '../lib/metrics'

interface RomVisualisationCardProps {
  metrics: ParsedSessionMetrics | undefined
  title?: string
}

export function RomVisualisationCard({
  metrics,
  title = 'Range of Motion (Per Repetition)',
}: RomVisualisationCardProps) {
  const reps = metrics?.repetitions ?? []
  const maxFlex = metrics?.summary['max_flexion_deg']
  const minExt = metrics?.summary['min_extension_deg']
  const overallRom = metrics?.summary['overall_rom_deg']

  const chartData = reps.map((r) => ({
    label: `Rep ${r.rep_index + 1}`,
    rom: Number(r.rom_deg.toFixed(1)),
    peakFlex: Number(r.peak_flexion_deg.toFixed(1)),
    minExt: Number(r.min_extension_deg.toFixed(1)),
    duration: r.total_duration_s,
    flagged: r.pause_detected || r.is_partial_rep,
    flagText: r.pause_detected ? 'Pause detected' : r.is_partial_rep ? 'Partial rep' : 'Normal',
  }))

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-slate-900">{title}</h2>
          <p className="text-xs text-slate-500">
            Seated knee flexion/extension excursion per detected repetition
          </p>
        </div>
        {metrics?.isProcessed && (
          <div className="flex flex-wrap gap-2 text-xs">
            <span className="rounded-lg bg-slate-100 px-2.5 py-1 font-medium text-slate-700">
              Min Ext: {formatDeg(minExt)}
            </span>
            <span className="rounded-lg bg-slate-100 px-2.5 py-1 font-medium text-slate-700">
              Max Flex: {formatDeg(maxFlex)}
            </span>
            <span className="rounded-lg bg-brand-50 px-2.5 py-1 font-semibold text-brand-700">
              ROM: {formatDeg(overallRom)}
            </span>
          </div>
        )}
      </div>

      {!metrics?.isProcessed || chartData.length === 0 ? (
        <div className="flex h-56 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50 text-sm text-slate-500">
          No repetition ROM data available for this session.
        </div>
      ) : (
        <div className="h-56 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748b' }} />
              <YAxis domain={[0, 140]} unit="°" tick={{ fontSize: 11, fill: '#64748b' }} />
              <Tooltip
                formatter={(value) => [`${typeof value === 'number' ? value.toFixed(1) : value}°`, 'Rep ROM']}
              />
              <Bar dataKey="rom" radius={[6, 6, 0, 0]}>
                {chartData.map((entry) => (
                  <Cell key={entry.label} fill={entry.flagged ? '#f59e0b' : '#1764e8'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      {chartData.some((d) => d.flagged) && (
        <p className="mt-2 text-xs text-amber-700">
          Amber bars indicate repetitions with a detected pause or partial range of motion.
        </p>
      )}
    </section>
  )
}
