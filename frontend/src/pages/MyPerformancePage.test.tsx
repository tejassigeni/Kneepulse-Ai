import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppRoutes } from '../App'
import { setAuthToken } from '../lib/api'

const PATIENT = {
  id: 'pat-1',
  patient_code: 'PAT-PERF-1',
  display_name: 'Alice Walker',
  created_at: '2026-12-01T08:00:00Z',
  updated_at: '2026-12-01T08:00:00Z',
}

const PHYSIO = {
  id: 'pt-1',
  display_name: 'Dr. Maya Lin',
  reference_code: 'PT-PERF-1',
  created_at: '2026-12-01T08:00:00Z',
  updated_at: '2026-12-01T08:00:00Z',
}

const SESSION = {
  id: 'ses-1',
  patient_id: 'pat-1',
  device_id: null,
  exercise_plan_id: 'plan-1',
  exercise_type: 'seated_knee_flexion_extension',
  affected_limb: 'right',
  started_at: '2026-12-13T10:00:00Z',
  ended_at: '2026-12-13T10:02:00Z',
  data_source: 'simulator',
  status: 'completed',
  notes: 'Demo run',
  created_at: '2026-12-13T10:00:00Z',
  updated_at: '2026-12-13T10:02:00Z',
}

const REPORT = {
  id: 'rep-1',
  session_id: 'ses-1',
  patient_id: 'pat-1',
  report_version: '1.0.0',
  scoring_config_version: 'score-cfg-1.0.0',
  baseline_version: 'b-0.1.0-n3-seated_knee_flexion_extension-right',
  target_config_version: 'plan-1-v1',
  overall_score: 79.4,
  score_category: 'near_target',
  data_quality_status: 'good',
  clinician_notes: null as string | null,
  review_status: 'unreviewed',
  reviewed_by_physiotherapist_id: null,
  reviewed_at: null,
  generated_at: '2026-12-13T10:02:10Z',
  created_at: '2026-12-13T10:02:10Z',
  updated_at: '2026-12-13T10:02:10Z',
  report_snapshot: {
    report_version: '1.0.0',
    session: {
      id: 'ses-1',
      patient_id: 'pat-1',
      exercise_type: 'seated_knee_flexion_extension',
      affected_limb: 'right',
      started_at: '2026-12-13T10:00:00Z',
      ended_at: '2026-12-13T10:02:00Z',
      duration_s: 120.0,
      data_source: 'simulator',
      status: 'completed',
      notes: null,
    },
    plan: {
      id: 'plan-1',
      title: 'Seated Knee Flexion & Extension',
      instructions: 'Extend smoothly without locking knee.',
    },
    overall_summary: {
      overall_score: 79.4,
      score_status: 'computed',
      category_code: 'near_target',
      category_label: 'Approaching Target',
      category_description: 'Most session metrics were near prescribed targets.',
      session_date: '2026-12-13T10:00:00Z',
      affected_limb: 'right',
      exercise_type: 'seated_knee_flexion_extension',
      data_source: 'simulator',
      is_simulated: true,
      duration_s: 120.0,
      total_repetitions: 8,
      average_rom_deg: 72.0,
      max_measured_rom_deg: 75.0,
      plain_english_assessment:
        'Your exercise-performance score was 79.4/100 (Approaching Target). You completed 8 repetitions.',
    },
    performance_score: {
      status: 'computed',
      overall_score: 79.4,
      category_code: 'near_target',
      category_label: 'Approaching Target',
      category_description: 'Most session metrics were near prescribed targets.',
      config_version: 'score-cfg-1.0.0',
      formula_summary: 'Overall = 0.35 × ROM Target Adherence + 0.25 × Movement Consistency + 0.20 × Tempo & Cadence Control + 0.20 × Exercise Completion',
      components: [
        {
          name: 'rom_adherence',
          label: 'ROM Target Adherence',
          available: true,
          score_0_100: 90.0,
          weight: 0.35,
          weighted_points: 31.5,
          measured_summary: '72.0° mean rep ROM',
          target_summary: '80.0° target ROM',
          explanation: 'Mean repetition ROM compared against target.',
        },
      ],
      disclaimer: 'It is NOT a medical recovery score, muscle-strength score, or injury-severity assessment.',
      targets_used: {},
    },
    baseline_comparison: {
      status: 'established',
      baseline_version: 'b-0.1.0-n3-seated_knee_flexion_extension-right',
      min_sessions_required: 3,
      included_session_count: 3,
      comparable_candidates: 4,
      excluded_sessions: [
        { session_id: 'ses-bad', started_at: '2026-12-09T10:00:00Z', reason: 'poor_data_quality (dropped 28.0% > 15.0%)' },
      ],
      baseline_note: 'Personalised baseline summarises comparable history and is never automatically a healthy target.',
      features: {},
      rows: [
        {
          metric_name: 'mean_rep_rom_deg',
          label: 'Average Repetition ROM',
          unit: 'deg',
          current_value: 72.0,
          baseline_mean: 80.0,
          baseline_std: 1.5,
          baseline_mad: 2.0,
          prescribed_target: 80.0,
          target_range_label: '80°',
          abs_diff_baseline: -8.0,
          pct_diff_baseline: -10.0,
          abs_diff_target: -8.0,
          pct_diff_target: -10.0,
          status: 'below_target',
          rule_id: 'RULE_MEAN_REP_ROM_DEG_BELOW_TARGET',
          plain_english: 'Your average knee movement was 8.0 degrees below your personal baseline (80.0°).',
        },
      ],
    },
    movement_analysis: {
      rom: { average_rom_deg: 72.0, max_rom_deg: 75.0, max_flexion_deg: 86.0, min_extension_deg: 11.0 },
      repetition_consistency: { consistency_score: 91.0, rom_cv_pct: 3.1 },
      movement_speed: { mean_extension_speed_dps: 54.0, mean_flexion_speed_dps: 52.0, extension_to_flexion_ratio: 1.04 },
      tempo_consistency: { mean_rep_duration_s: 3.6, rep_duration_std_s: 0.2, cadence_rpm: 15.0 },
      repetition_completion: { completed_repetitions: 8, partial_repetitions: 0, planned_repetitions: 8 },
      phase_analysis: { pause_count: 0, smoothness_rms_jerk: 505.0, summary: 'Detected 8 flexion/extension cycle(s) cleanly.' },
      data_quality: { status: 'good', dropped_pct: 0.0, gap_count: 0, estimated_fs_hz: 50.0 },
    },
    what_went_well: [
      {
        rule_id: 'RULE_REPS_ALL_PLANNED',
        metric_name: 'repetition_count',
        title: 'Planned Repetitions Completed',
        statement: 'You completed all 8 of your planned 8 repetitions cleanly.',
        evidence: { completed: 8, target: 8 },
      },
    ],
    areas_requiring_attention: [
      {
        rule_id: 'RULE_ROM_BELOW_BASELINE',
        metric_name: 'mean_rep_rom_deg',
        title: 'ROM Lower Than Personal Baseline',
        status: 'different_from_baseline',
        statement: 'Your average knee movement was 8.0 degrees below your personal baseline (80.0°).',
        evidence: { current: 72.0, baseline_mean: 80.0 },
      },
    ],
    ai_insights: {
      baseline_analysis: { status: 'established' },
      anomaly_detection: { anomalies_count: 0, events: [], explanation: 'No statistical movement anomalies detected.' },
      movement_classification: {
        predicted_class: 'normal',
        confidence_pct: 92.0,
        class_probabilities: { normal: 0.92, modified: 0.08 },
        model_version: '0.1.0',
        validation_status: 'experimental_synthetic_only',
        explanation: "Classifier assigned pattern 'normal' (92.0% confidence).",
      },
      experimental_prediction: { available: false, predictions: [], validation_status: 'experimental', note: 'Pending 3 sessions.' },
    },
    recommended_next_steps: {
      plan_guidance: 'Continue following your physiotherapist-approved plan.',
      discussion_topics: ['Discuss ROM difference with your physiotherapist.'],
      safety_note: 'Do not add new exercises or increase targets on your own.',
    },
    interpretation_rules_triggered: [
      { section: 'what_went_well', rule_id: 'RULE_REPS_ALL_PLANNED', metric_name: 'repetition_count', title: 'Planned', statement: 'All reps completed.', evidence: {} },
    ],
    clinical_safety_disclaimer: 'These insights are rehabilitation monitoring summaries, NOT medical diagnoses.',
  },
}

function installReportMocks(role: 'patient' | 'physiotherapist') {
  window.localStorage.setItem('kneepulse_auth_token', role === 'patient' ? 'tok-pat' : 'tok-pt')
  let currentReport = { ...REPORT }

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()

    if (url.endsWith('/health')) return new Response(JSON.stringify({ status: 'ok', service: 'KneePulse AI', version: '0.1.0', environment: 'test', timestamp: '' }), { status: 200 })
    if (url.endsWith('/health/ready')) return new Response(JSON.stringify({ status: 'ready', database: { ok: true, dialect: 'postgresql', latency_ms: 1.0, error: null } }), { status: 200 })
    if (url.endsWith('/auth/me')) {
      return new Response(
        JSON.stringify({
          role,
          actor_id: role === 'patient' ? 'pat-1' : 'pt-1',
          user_id: 'u-1',
          email: `${role}@kneepulse.dev`,
          display_name: role === 'patient' ? 'Alice Walker' : 'Dr. Maya Lin',
          subject: `${role}:${role === 'patient' ? 'pat-1' : 'pt-1'}`,
          auth_enforced: true,
        }),
        { status: 200 },
      )
    }
    if (url.endsWith('/patients/pat-1')) return new Response(JSON.stringify(PATIENT), { status: 200 })
    if (url.endsWith('/patients/pat-1/plans')) return new Response(JSON.stringify([]), { status: 200 })
    if (url.includes('/patients/pat-1/sessions')) return new Response(JSON.stringify({ items: [SESSION], total: 1, limit: 100, offset: 0 }), { status: 200 })
    if (url.endsWith('/patients/pat-1/baseline')) return new Response(JSON.stringify({ patient_id: 'pat-1', baseline_version: 'b-0.1.0-n3', session_count: 3, is_established: true, min_sessions_required: 3, features: {} }), { status: 200 })
    if (url.includes('/patients/pat-1/anomalies')) return new Response(JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }), { status: 200 })
    if (url.includes('/patients/pat-1/predictions')) return new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), { status: 200 })
    if (url.endsWith('/patients/pat-1/physiotherapists')) return new Response(JSON.stringify([]), { status: 200 })
    if (url.endsWith('/sessions/ses-1/metrics')) return new Response(JSON.stringify([]), { status: 200 })
    if (url.endsWith('/sessions/ses-1/symptoms')) return new Response(JSON.stringify([]), { status: 200 })
    if (url.endsWith('/sessions/ses-1/performance-report')) return new Response(JSON.stringify(currentReport), { status: 200 })
    if (url.includes('/patients/pat-1/performance-reports')) return new Response(JSON.stringify({ items: [currentReport], total: 1, limit: 50, offset: 0 }), { status: 200 })
    if (url.endsWith('/performance-reports/rep-1/review') && method === 'PATCH') {
      const body = JSON.parse(String(init?.body))
      currentReport = { ...currentReport, review_status: body.review_status, clinician_notes: body.clinician_notes }
      return new Response(JSON.stringify(currentReport), { status: 200 })
    }
    if (url.endsWith('/physiotherapists/pt-1')) return new Response(JSON.stringify(PHYSIO), { status: 200 })
    if (url.endsWith('/physiotherapists/pt-1/patients')) return new Response(JSON.stringify([{ assignment_id: 'a-1', assignment_status: 'active', assigned_at: '2026-12-01T08:00:00Z', patient: PATIENT }]), { status: 200 })

    return new Response(JSON.stringify({ detail: `Unmocked ${method} ${url}` }), { status: 404 })
  })

  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => {
  window.localStorage.clear()
  setAuthToken(null)
  vi.unstubAllGlobals()
})

describe('My Performance — Personalised Knee Performance Report', () => {
  it('renders all 7 patient report sections, plain-English comparison, AI findings, and safety notice', async () => {
    installReportMocks('patient')
    render(
      <MemoryRouter initialEntries={['/patient/performance']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    await waitFor(() =>
      expect(screen.getByText(/79\.4 \/ 100/)).toBeInTheDocument(),
    )
    expect(screen.getByText('My Performance — Personalised Knee Performance Report')).toBeInTheDocument()
    expect(screen.getAllByText(/8\.0 degrees below your personal baseline/).length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('You completed all 8 of your planned 8 repetitions cleanly.')).toBeInTheDocument()
    expect(screen.getByText(/Classifier assigned pattern 'normal'/)).toBeInTheDocument()
    expect(screen.getByText(/NOT medical diagnoses/)).toBeInTheDocument()
  })

  it('allows physiotherapist to inspect detailed report evidence and save clinician review notes', async () => {
    installReportMocks('physiotherapist')
    render(
      <MemoryRouter initialEntries={['/physio/patient']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    await waitFor(() => expect(screen.getByText('Performance Report')).toBeInTheDocument())
    fireEvent.click(screen.getByRole('button', { name: 'Performance Report' }))

    await waitFor(() =>
      expect(screen.getByText('Comparable Baseline Statistics & Quality Audit')).toBeInTheDocument(),
    )
    expect(screen.getByText(/poor_data_quality/)).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Physiotherapist Comments'), {
      target: { value: 'Discuss pace and ROM gently next visit.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save Clinician Review' }))

    await waitFor(() =>
      expect(screen.getByText('Clinician review & comments saved.')).toBeInTheDocument(),
    )
  })
})
