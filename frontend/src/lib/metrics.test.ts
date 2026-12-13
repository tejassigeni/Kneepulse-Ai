import { describe, expect, it } from 'vitest'
import type { ProcessedMetric, RehabilitationSession, SymptomReport } from '../lib/api'
import { buildRecoveryTrend, parseSessionMetrics } from './metrics'

const mkMetric = (
  name: string,
  val: number,
  win = 'full_session',
  meta: Record<string, unknown> | null = null,
): ProcessedMetric => ({
  id: `${name}-${win}`,
  session_id: 's1',
  metric_name: name,
  metric_value: val,
  unit: 'deg',
  measurement_window: win,
  algorithm_version: '0.1.0',
  calculated_at: '2026-12-13T10:00:00Z',
  metadata: meta,
})

describe('parseSessionMetrics', () => {
  it('separates full-session summary and sorted per-rep metrics', () => {
    const parsed = parseSessionMetrics([
      mkMetric('overall_rom_deg', 85.4),
      mkMetric('consistency_score', 97.2),
      mkMetric('rep_rom_deg', 83.0, 'rep_2', {
        rep_index: 1,
        rom_deg: 83.0,
        peak_flexion_deg: 89.0,
        min_extension_deg: 6.0,
        total_duration_s: 3.1,
        pause_detected: true,
      }),
      mkMetric('rep_rom_deg', 86.0, 'rep_1', {
        rep_index: 0,
        rom_deg: 86.0,
        peak_flexion_deg: 90.0,
        min_extension_deg: 4.0,
        total_duration_s: 3.0,
        pause_detected: false,
      }),
    ])

    expect(parsed.isProcessed).toBe(true)
    expect(parsed.summary['overall_rom_deg']).toBe(85.4)
    expect(parsed.repetitions).toHaveLength(2)
    expect(parsed.repetitions[0].rep_index).toBe(0)
    expect(parsed.repetitions[1].pause_detected).toBe(true)
  })

  it('builds chronological recovery trend with latest symptom values', () => {
    const sessions: RehabilitationSession[] = [
      {
        id: 's2',
        patient_id: 'p1',
        device_id: null,
        exercise_type: 'seated_knee_flexion_extension',
        affected_limb: 'right',
        started_at: '2026-12-12T10:00:00Z',
        ended_at: null,
        data_source: 'simulator',
        status: 'completed',
        notes: null,
        created_at: '2026-12-12T10:00:00Z',
        updated_at: '2026-12-12T10:00:00Z',
      },
      {
        id: 's1',
        patient_id: 'p1',
        device_id: null,
        exercise_type: 'seated_knee_flexion_extension',
        affected_limb: 'right',
        started_at: '2026-12-10T10:00:00Z',
        ended_at: null,
        data_source: 'simulator',
        status: 'completed',
        notes: null,
        created_at: '2026-12-10T10:00:00Z',
        updated_at: '2026-12-10T10:00:00Z',
      },
    ]
    const metricsMap = {
      s1: parseSessionMetrics([mkMetric('overall_rom_deg', 72.0), mkMetric('consistency_score', 88.0)]),
      s2: parseSessionMetrics([mkMetric('overall_rom_deg', 85.0), mkMetric('consistency_score', 96.0)]),
    }
    const symptomsMap: Record<string, SymptomReport[]> = {
      s2: [
        {
          id: 'sym1',
          session_id: 's2',
          pain_score: 3,
          stiffness_score: 2,
          swelling_reported: false,
          notes: null,
          submitted_at: '2026-12-12T10:30:00Z',
        },
      ],
    }

    const trend = buildRecoveryTrend(sessions, metricsMap, symptomsMap)
    expect(trend).toHaveLength(2)
    expect(trend[0].sessionId).toBe('s1')
    expect(trend[1].overallRom).toBe(85.0)
    expect(trend[1].painScore).toBe(3)
  })
})
