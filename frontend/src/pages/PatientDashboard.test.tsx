import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppRoutes } from '../App'

const PATIENT = {
  id: 'pat-1',
  patient_code: 'PAT-SIM-001',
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
    started_at: '2026-12-12T10:00:00Z',
    ended_at: '2026-12-12T10:15:00Z',
    data_source: 'simulator',
    status: 'completed',
    notes: 'Simulated run',
    created_at: '2026-12-12T10:00:00Z',
    updated_at: '2026-12-12T10:15:00Z',
  },
]

const METRICS = [
  {
    id: 'm1',
    session_id: 'ses-1',
    metric_name: 'overall_rom_deg',
    metric_value: 84.9,
    unit: 'deg',
    measurement_window: 'full_session',
    algorithm_version: '0.1.0',
    calculated_at: '2026-12-12T10:16:00Z',
    metadata: null,
  },
  {
    id: 'm2',
    session_id: 'ses-1',
    metric_name: 'consistency_score',
    metric_value: 98.5,
    unit: 'score_0_100',
    measurement_window: 'full_session',
    algorithm_version: '0.1.0',
    calculated_at: '2026-12-12T10:16:00Z',
    metadata: null,
  },
  {
    id: 'm3',
    session_id: 'ses-1',
    metric_name: 'repetition_count',
    metric_value: 3,
    unit: 'count',
    measurement_window: 'full_session',
    algorithm_version: '0.1.0',
    calculated_at: '2026-12-12T10:16:00Z',
    metadata: null,
  },
  {
    id: 'm4',
    session_id: 'ses-1',
    metric_name: 'rep_rom_deg',
    metric_value: 84.7,
    unit: 'deg',
    measurement_window: 'rep_1',
    algorithm_version: '0.1.0',
    calculated_at: '2026-12-12T10:16:00Z',
    metadata: {
      rep_index: 0,
      rom_deg: 84.7,
      peak_flexion_deg: 90.0,
      min_extension_deg: 5.3,
      start_flexion_deg: 90.0,
      return_flexion_deg: 89.8,
      total_duration_s: 3.2,
      mean_extension_speed_dps: 65.0,
      mean_flexion_speed_dps: 66.0,
      pause_detected: false,
      is_partial_rep: false,
    },
  },
]

function installMockApi(options?: { emptyPatients?: boolean }) {
  window.localStorage.setItem('kneepulse_auth_token', 'patient-jwt')
  const symptomsList = [
    {
      id: 'sym-1',
      session_id: 'ses-1',
      pain_score: 2,
      stiffness_score: 3,
      swelling_reported: false,
      notes: 'Initial log',
      submitted_at: '2026-12-12T10:20:00Z',
    },
  ]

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
          role: options?.emptyPatients ? 'admin' : 'patient',
          actor_id: options?.emptyPatients ? null : 'pat-1',
          user_id: 'usr-1',
          email: 'demo@example.com',
          display_name: options?.emptyPatients ? 'Admin' : 'Demo Rehab Patient',
          subject: options?.emptyPatients ? 'admin' : 'patient:pat-1',
          auth_enforced: true,
        }),
        { status: 200 },
      )
    }
    if (url.endsWith('/patients/pat-1') && method === 'GET') {
      return new Response(JSON.stringify(PATIENT), { status: 200 })
    }
    if (url.endsWith('/patients/pat-1/plans') && method === 'GET') {
      return new Response(JSON.stringify([]), { status: 200 })
    }
    if (url.includes('/patients?') && method === 'GET') {
      const items = options?.emptyPatients ? [] : [PATIENT]
      return new Response(JSON.stringify({ items, total: items.length, limit: 100, offset: 0 }), { status: 200 })
    }
    if (url.endsWith('/patients/pat-1') && method === 'PATCH') {
      const body = JSON.parse(String(init?.body))
      return new Response(JSON.stringify({ ...PATIENT, display_name: body.display_name }), { status: 200 })
    }
    if (url.includes('/patients/pat-1/sessions')) {
      return new Response(JSON.stringify({ items: SESSIONS, total: 1, limit: 100, offset: 0 }), { status: 200 })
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
            overall_rom_deg: { mean: 85.0, std: 1.0, median: 85.0, mad_scale: 2.0, min_val: 84.0, max_val: 86.0, count: 3 },
          },
        }),
        { status: 200 },
      )
    }
    if (url.includes('/patients/pat-1/anomalies')) {
      return new Response(
        JSON.stringify({
          items: [
            {
              id: 'anom-1',
              patient_id: 'pat-1',
              session_id: 'ses-1',
              anomaly_type: 'rom_drop',
              severity: 'medium',
              detection_score: 0.72,
              event_timestamp: '2026-12-12T10:17:00Z',
              baseline_version: 'b-0.1.0-n3',
              model_version: '0.1.0',
              supporting_evidence: { baseline_median_deg: 85.0, observed_deg: 71.0 },
              review_status: 'unreviewed',
              created_at: '2026-12-12T10:17:00Z',
            },
          ],
          total: 1,
          limit: 100,
          offset: 0,
        }),
        { status: 200 },
      )
    }
    if (url.includes('/patients/pat-1/predictions')) {
      return new Response(
        JSON.stringify({
          items: [
            {
              id: 'pred-1',
              patient_id: 'pat-1',
              session_id: 'ses-1',
              predicted_metric: 'next_session_overall_rom_deg',
              prediction_horizon: 'next_session',
              predicted_value: 86.2,
              unit: 'deg',
              confidence_interval_low: 82.0,
              confidence_interval_high: 90.4,
              model_version: 'exp-0.1.0',
              generated_at: '2026-12-12T10:18:00Z',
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
    if (url.endsWith('/patients/pat-1/physiotherapists')) {
      return new Response(
        JSON.stringify([
          {
            assignment_id: 'asg-1',
            assignment_status: 'active',
            assigned_at: '2026-12-01T09:00:00Z',
            physiotherapist: {
              id: 'pt-1',
              display_name: 'Dr. Alex Physio',
              reference_code: 'PT-001',
              created_at: '2026-12-01T08:00:00Z',
              updated_at: '2026-12-01T08:00:00Z',
            },
          },
        ]),
        { status: 200 },
      )
    }
    if (url.endsWith('/sessions/ses-1/metrics')) {
      return new Response(JSON.stringify(METRICS), { status: 200 })
    }
    if (url.endsWith('/sessions/ses-1/symptoms') && method === 'GET') {
      return new Response(JSON.stringify(symptomsList), { status: 200 })
    }
    if (url.endsWith('/sessions/ses-1/symptoms') && method === 'POST') {
      const body = JSON.parse(String(init?.body))
      const created = {
        id: 'sym-2',
        session_id: 'ses-1',
        pain_score: body.pain_score,
        stiffness_score: body.stiffness_score,
        swelling_reported: body.swelling_reported,
        notes: body.notes ?? null,
        submitted_at: '2026-12-12T10:25:00Z',
      }
      symptomsList.unshift(created)
      return new Response(JSON.stringify(created), { status: 201 })
    }
    return new Response(JSON.stringify({ detail: `Unmocked ${method} ${url}` }), { status: 404 })
  })

  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => {
  window.localStorage.clear()
  vi.unstubAllGlobals()
})

describe('Patient Dashboard Application', () => {
  it('renders overview KPIs, alerts, and experimental forecast from API', async () => {
    installMockApi()
    render(
      <MemoryRouter initialEntries={['/patient']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    await waitFor(() =>
      expect(screen.getByText(/Rehabilitation Overview · Demo Rehab Patient/)).toBeInTheDocument(),
    )
    expect(screen.getByText('84.9°')).toBeInTheDocument()
    expect(screen.getByText('Established')).toBeInTheDocument()
    expect(screen.getByText('Range of Motion Drop')).toBeInTheDocument()
    expect(screen.getByText('86.2°')).toBeInTheDocument()
    expect(screen.getByText(/Experimental ML forecast/i)).toBeInTheDocument()
  })

  it('displays session report and submits new symptom entry', async () => {
    const fetchMock = installMockApi()
    render(
      <MemoryRouter initialEntries={['/patient/sessions']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    await waitFor(() => expect(screen.getByText('Session History (1)')).toBeInTheDocument())
    expect(screen.getByText('Repetition Table')).toBeInTheDocument()
    expect(screen.getByText('84.7°')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Notes (optional)'), {
      target: { value: 'Feeling looser today' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Log Symptoms' }))

    await waitFor(() => expect(screen.getByText('Symptom report saved.')).toBeInTheDocument())
    expect(screen.getByText(/Feeling looser today/)).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/sessions/ses-1/symptoms'),
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('displays assigned physiotherapist and updates patient profile name', async () => {
    installMockApi()
    render(
      <MemoryRouter initialEntries={['/patient/profile']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    await waitFor(() => expect(screen.getByText('Dr. Alex Physio')).toBeInTheDocument())
    const input = screen.getByLabelText('Display Name')
    fireEvent.change(input, { target: { value: 'Updated Demo Patient' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(screen.getByText('Patient profile updated.')).toBeInTheDocument())
  })

  it('shows empty state when no patients exist in backend', async () => {
    installMockApi({ emptyPatients: true })
    render(
      <MemoryRouter initialEntries={['/patient']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    await waitFor(() =>
      expect(screen.getByText('No patients registered yet')).toBeInTheDocument(),
    )
  })
})
