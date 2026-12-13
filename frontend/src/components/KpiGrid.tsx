import type { AnomalyEvent, PatientBaseline, RehabilitationSession } from '../lib/api'
import { formatDeg, type ParsedSessionMetrics } from '../lib/metrics'

interface KpiGridProps {
  sessions: RehabilitationSession[]
  metricsBySessionId: Record<string, ParsedSessionMetrics>
  baseline: PatientBaseline | null
  anomalies: AnomalyEvent[]
}

function Card({
  label,
  value,
  sub,
  badge,
  badgeTone = 'slate',
}: {
  label: string
  value: string
  sub: string
  badge?: string
  badgeTone?: 'slate' | 'emerald' | 'amber' | 'rose'
}) {
  const badgeColors = {
    slate: 'bg-slate-100 text-slate-700',
    emerald: 'bg-emerald-100 text-emerald-800',
    amber: 'bg-amber-100 text-amber-800',
    rose: 'bg-rose-100 text-rose-800',
  }
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium tracking-wide text-slate-500 uppercase">{label}</span>
        {badge && (
          <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${badgeColors[badgeTone]}`}>
            {badge}
          </span>
        )}
      </div>
      <div className="mt-2 text-2xl font-bold tracking-tight text-slate-900">{value}</div>
      <div className="mt-1 text-xs text-slate-500">{sub}</div>
    </div>
  )
}

export function KpiGrid({ sessions, metricsBySessionId, baseline, anomalies }: KpiGridProps) {
  const processedSessions = sessions.filter((s) => metricsBySessionId[s.id]?.isProcessed)
  const latestProcessed = processedSessions[0]
  const latestSummary = latestProcessed ? metricsBySessionId[latestProcessed.id]?.summary : undefined

  const latestRom = latestSummary?.['overall_rom_deg']
  const latestConsistency = latestSummary?.['consistency_score']
  const baseRom = baseline?.features['overall_rom_deg']?.median

  let romDeltaLabel = 'No processed session yet'
  if (latestRom !== undefined && baseRom !== undefined) {
    const delta = latestRom - baseRom
    const sign = delta >= 0 ? '+' : ''
    romDeltaLabel = `${sign}${delta.toFixed(1)}° vs personal baseline`
  } else if (latestRom !== undefined) {
    romDeltaLabel = `${latestSummary?.['repetition_count'] ?? 0} reps recorded`
  }

  const unreviewedCount = anomalies.filter((a) => a.review_status === 'unreviewed').length

  return (
    <section aria-label="Key rehabilitation metrics" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
      <Card
        label="Latest Session ROM"
        value={formatDeg(latestRom)}
        sub={romDeltaLabel}
        badge={latestProcessed?.data_source === 'simulator' ? 'SIMULATED' : undefined}
        badgeTone="amber"
      />
      <Card
        label="Personalised Baseline"
        value={formatDeg(baseRom)}
        sub={
          baseline
            ? `${baseline.session_count}/${baseline.min_sessions_required} sessions`
            : 'Not computed'
        }
        badge={baseline?.is_established ? 'Established' : 'Learning'}
        badgeTone={baseline?.is_established ? 'emerald' : 'amber'}
      />
      <Card
        label="Consistency Score"
        value={latestConsistency !== undefined ? `${latestConsistency.toFixed(1)} / 100` : '—'}
        sub={
          latestSummary?.['rom_cv_pct'] !== undefined
            ? `ROM variation ${latestSummary['rom_cv_pct'].toFixed(1)}% CV`
            : 'Requires processed session'
        }
      />
      <Card
        label="Exercise Sessions"
        value={String(sessions.length)}
        sub={`${processedSessions.length} processed · ${sessions.filter((s) => s.status === 'completed').length} completed`}
      />
      <Card
        label="Movement Alerts"
        value={String(anomalies.length)}
        sub={unreviewedCount > 0 ? `${unreviewedCount} unreviewed` : 'All reviewed or clear'}
        badge={unreviewedCount > 0 ? 'Attention' : 'Clear'}
        badgeTone={unreviewedCount > 0 ? 'rose' : 'emerald'}
      />
    </section>
  )
}
