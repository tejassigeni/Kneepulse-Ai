import type {
  ExercisePerformanceScore,
  ProcessedMetric,
  RehabilitationSession,
  SymptomReport,
} from './api'

export interface RepetitionDetail {
  rep_index: number
  rom_deg: number
  peak_flexion_deg: number
  min_extension_deg: number
  start_flexion_deg: number
  return_flexion_deg: number
  total_duration_s: number
  mean_extension_speed_dps: number
  mean_flexion_speed_dps: number
  pause_detected: boolean
  is_partial_rep: boolean
}

export interface ParsedSessionMetrics {
  summary: Record<string, number>
  repetitions: RepetitionDetail[]
  performanceScore: ExercisePerformanceScore | null
  isProcessed: boolean
  algorithmVersion: string | null
  calculatedAt: string | null
}

function numMeta(meta: Record<string, unknown>, key: string, fallback = 0): number {
  const val = meta[key]
  return typeof val === 'number' && Number.isFinite(val) ? val : fallback
}

export function parseSessionMetrics(rows: ProcessedMetric[]): ParsedSessionMetrics {
  const summary: Record<string, number> = {}
  const repetitions: RepetitionDetail[] = []
  let performanceScore: ExercisePerformanceScore | null = null
  let algorithmVersion: string | null = null
  let calculatedAt: string | null = null

  for (const row of rows) {
    if (!algorithmVersion) algorithmVersion = row.algorithm_version
    if (!calculatedAt) calculatedAt = row.calculated_at

    if (row.measurement_window === 'full_session') {
      summary[row.metric_name] = row.metric_value
      if (row.metric_name === 'exercise_performance_score' && row.metadata) {
        performanceScore = row.metadata as unknown as ExercisePerformanceScore
      }
    } else if (row.metric_name === 'rep_rom_deg' && row.metadata) {
      const m = row.metadata
      repetitions.push({
        rep_index: numMeta(m, 'rep_index', repetitions.length),
        rom_deg: numMeta(m, 'rom_deg', row.metric_value),
        peak_flexion_deg: numMeta(m, 'peak_flexion_deg'),
        min_extension_deg: numMeta(m, 'min_extension_deg'),
        start_flexion_deg: numMeta(m, 'start_flexion_deg'),
        return_flexion_deg: numMeta(m, 'return_flexion_deg'),
        total_duration_s: numMeta(m, 'total_duration_s'),
        mean_extension_speed_dps: numMeta(m, 'mean_extension_speed_dps'),
        mean_flexion_speed_dps: numMeta(m, 'mean_flexion_speed_dps'),
        pause_detected: Boolean(m['pause_detected']),
        is_partial_rep: Boolean(m['is_partial_rep']),
      })
    }
  }

  repetitions.sort((a, b) => a.rep_index - b.rep_index)
  return {
    summary,
    repetitions,
    performanceScore,
    isProcessed: Object.keys(summary).length > 0,
    algorithmVersion,
    calculatedAt,
  }
}

export interface RecoveryTrendPoint {
  sessionId: string
  sessionLabel: string
  startedAt: string
  overallRom: number
  maxFlexion: number
  minExtension: number
  consistency: number
  painScore: number | null
  stiffnessScore: number | null
  dataSource: RehabilitationSession['data_source']
}

export function buildRecoveryTrend(
  sessions: RehabilitationSession[],
  metricsBySessionId: Record<string, ParsedSessionMetrics>,
  symptomsBySessionId: Record<string, SymptomReport[]>,
): RecoveryTrendPoint[] {
  const chronological = [...sessions].sort(
    (a, b) => new Date(a.started_at).getTime() - new Date(b.started_at).getTime(),
  )

  const points: RecoveryTrendPoint[] = []
  for (const ses of chronological) {
    const parsed = metricsBySessionId[ses.id]
    if (!parsed || !parsed.isProcessed) continue
    const rom = parsed.summary['overall_rom_deg']
    const cons = parsed.summary['consistency_score']
    if (rom === undefined || cons === undefined) continue

    const reports = symptomsBySessionId[ses.id] ?? []
    const latestSym = reports[0]
    const d = new Date(ses.started_at)
    const label = d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })

    points.push({
      sessionId: ses.id,
      sessionLabel: `${label} (#${points.length + 1})`,
      startedAt: ses.started_at,
      overallRom: Number(rom.toFixed(1)),
      maxFlexion: Number((parsed.summary['max_flexion_deg'] ?? rom).toFixed(1)),
      minExtension: Number((parsed.summary['min_extension_deg'] ?? 0).toFixed(1)),
      consistency: Number(cons.toFixed(1)),
      painScore: latestSym ? latestSym.pain_score : null,
      stiffnessScore: latestSym ? latestSym.stiffness_score : null,
      dataSource: ses.data_source,
    })
  }
  return points
}

export function formatDeg(value: number | undefined | null, digits = 1): string {
  if (value === undefined || value === null || !Number.isFinite(value)) return '—'
  return `${value.toFixed(digits)}°`
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString(undefined, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
}

export function formatExerciseName(slug: string): string {
  return slug
    .split('_')
    .map((w) => (w ? w[0].toUpperCase() + w.slice(1) : w))
    .join(' ')
}
