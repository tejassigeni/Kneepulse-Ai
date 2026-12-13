import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppRoutes } from '../App'
import { setAuthToken } from '../lib/api'

const PHYSIO = {
  id: 'pt-1',
  display_name: 'Dr. Morgan Patel',
  reference_code: 'PT-DEMO-01',
  created_at: '2026-12-01T08:00:00Z',
  updated_at: '2026-12-01T08:00:00Z',
}

const PATIENT = {
  id: 'pat-1',
  patient_code: 'PAT-SIM-DEMO',
  display_name: 'Demo Rehab Patient',
  created_at: '2026-12-10T09:00:00Z',
  updated_at: '2026-12-10T09:00:00Z',
}

const SESSIONS = [
  {
    id: 'ses-1',
    patient_id: 'pat-1',
    device_id: null,
    exercise_type: 'seated_knee_flexion_extension',
    affected_limb: 'right',
    started_at: '2026-12-10T10:00:00Z',
    ended_at: '2026-12-10T10:15:00Z',
    data_source: 'simulator',
    status: 'completed',
    notes: 'Baseline run',
    created_at: '2026-12-10T10:00:00Z',
    updated_at: '2026-12-10T10:15:00Z',
  },
  {
    id: 'ses-2',
    patient_id: 'pat-1',
    device_id: null,
    exercise_type: 'seated_knee_flexion_extension',
    affected_limb: 'right',
    started_at: '2026-12-12T10:00:00Z',
    ended_at: '2026-12-12T10:15:00Z',
    data_source: 'simulator',
    status: 'completed',
    notes: 'Reduced flexion run',
    created_at: '2026-12-12T10:00:00Z',
    updated_at: '2026-12-12T10:15:00Z',
  },
]

function mkMetrics(sessionId: string, rom: number, cons: number) {
  return [
    {
      id: `${sessionId}-rom`,
      session_id: sessionId,
      metric_name: 'overall_rom_deg',
      metric_value: rom,
      unit: 'deg',
      measurement_window: 'full_session',
      algorithm_version: '0.1.0',
      calculated_at: '2026-12-12T10:16:00Z',
      metadata: null,
    },
    {
      id: `${sessionId}-cons`,
      session_id: sessionId,
      metric_name: 'consistency_score',
      metric_value: cons,
      unit: 'score_0_100',
      measurement_window: 'full_session',
      algorithm_version: '0.1.0',
      calculated_at: '2026-12-12T10:16:00Z',
      metadata: null,
    },
    {
      id: `${sessionId}-spd`,
      session_id: sessionId,
      metric_name: 'mean_extension_speed_dps',
      metric_value: 62.0,
      unit: 'deg/s',
      measurement_window: 'full_session',
      algorithm_version: '0.1.0',
      calculated_at: '2026-12-12T10:16:00Z',
      metadata: null,
    },
  ]
}

function installPhysioMock() {
  window.localStorage.setItem('kneepulse_auth_token', 'physio-scoped-jwt')
  let anomaly = {
    id: 'anom-1',
    patient_id: 'pat-1',
    session_id: 'ses-2',
    anomaly_type: 'rom_drop',
    severity: 'high',
    detection_score: 0.88,
    event_timestamp: '2026-12-12T10:20:00Z',
    baseline_version: 'b-0.1.0-n3',
    model_version: '0.1.0',
    supporting_evidence: { baseline_median_deg: 85.0, observed_deg: 42.0 },
    review_status: 'unreviewed',
    created_at: '2026-12-12T10:20:00Z',
  }

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()

    if (url.endsWith('/health')) {
      return new Response(
        JSON.stringify({ status: 'ok', service: 'KneePulse AI', version: '0.1.0', environment: 'test', timestamp: '' }),
        { status: 200 },
      )
    }
    if (url.endsWith('/health/ready')) {
      return new Response(
        JSON.stringify({ status: 'ready', database: { ok: true, dialect: 'postgresql', latency_ms: 1.0, error: null } }),
        { status: 200 },
      )
    }
    if (url.endsWith('/auth/me') && method === 'GET') {
      return new Response(
        JSON.stringify({
          role: 'physiotherapist',
          actor_id: 'pt-1',
          user_id: 'usr-pt-1',
          email: 'pt1@clinic.dev',
          display_name: 'Dr. Morgan Patel',
          subject: 'physiotherapist:pt-1',
          auth_enforced: true,
        }),
        { status: 200 },
      )
    }
    if (url.endsWith('/physiotherapists/pt-1') && method === 'GET') {
      return new Response(JSON.stringify(PHYSIO), { status: 200 })
    }
    if (url.endsWith('/patients/pat-1/plans') && method === 'GET') {
      return new Response(JSON.stringify([]), { status: 200 })
    }
    if (url.endsWith('/auth/token') && method === 'POST') {
      return new Response(
        JSON.stringify({
          access_token: 'physio-scoped-jwt',
          token_type: 'bearer',
          role: 'physiotherapist',
          actor_id: 'pt-1',
          expires_in_seconds: 28800,
        }),
        { status: 200 },
      )
    }
    if (url.includes('/physiotherapists?') && method === 'GET') {
      return new Response(JSON.stringify({ items: [PHYSIO], total: 1, limit: 100, offset: 0 }), { status: 200 })
    }
    if (url.endsWith('/physiotherapists/pt-1/patients')) {
      return new Response(
        JSON.stringify([
          {
            assignment_id: 'asg-1',
            assignment_status: 'active',
            assigned_at: '2026-12-01T09:00:00Z',
            patient: PATIENT,
          },
        ]),
        { status: 200 },
      )
    }
    if (url.includes('/patients/pat-1/sessions')) {
      return new Response(JSON.stringify({ items: SESSIONS, total: 2, limit: 100, offset: 0 }), { status: 200 })
    }
    if (url.endsWith('/patients/pat-1/baseline')) {
      return new Response(
        JSON.stringify({
          patient_id: 'pat-1',
          baseline_version: 'b-0.1.0-n3',
          session_count: 3,
          is_established: true,
          min_sessions_required: 3,
          features: {
            overall_rom_deg: { mean: 84.0, std: 1.0, median: 85.0, mad_scale: 2.0, min_val: 82.0, max_val: 86.0, count: 3 },
          },
        }),
        { status: 200 },
      )
    }
    if (url.includes('/patients/pat-1/anomalies')) {
      return new Response(JSON.stringify({ items: [anomaly], total: 1, limit: 100, offset: 0 }), { status: 200 })
    }
    if (url.includes('/patients/pat-1/predictions')) {
      return new Response(
        JSON.stringify({
          items: [
            {
              id: 'pred-1',
              patient_id: 'pat-1',
              session_id: 'ses-2',
              predicted_metric: 'next_session_overall_rom_deg',
              prediction_horizon: 'next_session',
              predicted_value: 68.5,
              unit: 'deg',
              confidence_interval_low: 61.0,
              confidence_interval_high: 76.0,
              model_version: 'exp-0.1.0',
              generated_at: '2026-12-12T10:25:00Z',
              input_summary: { experimental_disclaimer: 'Experimental ML forecast — not clinically validated.' },
              validation_status: 'experimental',
            },
          ],
          total: 1,
          limit: 50,
          offset: 0,
        }),
        { status: 200 },
      )
    }
    if (url.endsWith('/sessions/ses-1/metrics')) {
      return new Response(JSON.stringify(mkMetrics('ses-1', 85.0, 97.0)), { status: 200 })
    }
    if (url.endsWith('/sessions/ses-2/metrics')) {
      return new Response(JSON.stringify(mkMetrics('ses-2', 42.0, 74.0)), { status: 200 })
    }
    if (url.includes('/symptoms')) {
      return new Response(JSON.stringify([]), { status: 200 })
    }
    if (url.endsWith('/sessions/ses-1/compare/ses-2')) {
      return new Response(
        JSON.stringify({
          session_a_id: 'ses-1',
          session_b_id: 'ses-2',
          patient_id: 'pat-1',
          deltas: [
            { metric_name: 'overall_rom_deg', session_a_value: 85.0, session_b_value: 42.0, delta: -43.0, pct_change: -50.6 },
            { metric_name: 'consistency_score', session_a_value: 97.0, session_b_value: 74.0, delta: -23.0, pct_change: -23.7 },
          ],
          summary: {
            overall_rom_delta_deg: -43.0,
            consistency_delta: -23.0,
            mean_extension_speed_delta_dps: -10.0,
          },
        }),
        { status: 200 },
      )
    }
    if (url.endsWith('/anomalies/anom-1/review') && method === 'PATCH') {
      const body = JSON.parse(String(init?.body))
      anomaly = { ...anomaly, review_status: body.review_status }
      return new Response(JSON.stringify(anomaly), { status: 200 })
    }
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

describe('Physiotherapist Portal Application', () => {
  it('renders caseload overview with scoped RBAC token and opens patient workspace', async () => {
    const fetchMock = installPhysioMock()
    render(
      <MemoryRouter initialEntries={['/physio']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    await waitFor(() =>
      expect(screen.getByText(/Caseload Overview · Dr. Morgan Patel/)).toBeInTheDocument(),
    )
    expect(screen.getByText('Demo Rehab Patient')).toBeInTheDocument()
    expect(screen.getByText('42.0°')).toBeInTheDocument()
    expect(screen.getByText('1 unreviewed')).toBeInTheDocument()
    expect(screen.getByText('RBAC: Physiotherapist')).toBeInTheDocument()

    // Confirm scoped Authorization header was sent on caseload fetch
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/physiotherapists/pt-1/patients'),
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: 'Bearer physio-scoped-jwt' }),
      }),
    )

    // Open Patient Workspace
    fireEvent.click(screen.getByRole('button', { name: 'Open Workspace' }))
    await waitFor(() =>
      expect(screen.getByText('Individual Session History & Movement Analytics')).toBeInTheDocument(),
    )

    // Session Comparison tab
    fireEvent.click(screen.getByRole('button', { name: 'Session Comparison' }))
    fireEvent.click(screen.getByRole('button', { name: 'Compare Sessions' }))
    await waitFor(() => expect(screen.getByText('-43.0°')).toBeInTheDocument())

    // Anomaly Reports tab + triage review
    fireEvent.click(screen.getByRole('button', { name: 'AI Anomaly Reports' }))
    expect(screen.getByText('rom_drop')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }))
    await waitFor(() => expect(screen.getByText('Anomaly marked as confirmed.')).toBeInTheDocument())

    // Experimental Predictions tab
    fireEvent.click(screen.getByRole('button', { name: 'Experimental Predictions' }))
    expect(screen.getByText('68.5°')).toBeInTheDocument()
    expect(screen.getByText(/Experimental ML forecast/i)).toBeInTheDocument()

    // Progress Report tab
    fireEvent.click(screen.getByRole('button', { name: 'Progress Report' }))
    expect(screen.getByText('Rehabilitation Progress Report')).toBeInTheDocument()
    expect(screen.getByText(/85\.0° → 42\.0°/)).toBeInTheDocument()
  })
})
