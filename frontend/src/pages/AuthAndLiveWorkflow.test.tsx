import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppRoutes } from '../App'
import { setAuthToken } from '../lib/api'

const PATIENT = {
  id: 'pat-1',
  patient_code: 'PAT-DEMO-01',
  display_name: 'Alice Walker',
  created_at: '2026-12-01T08:00:00Z',
  updated_at: '2026-12-01T08:00:00Z',
}

const PHYSIO = {
  id: 'pt-1',
  display_name: 'Dr. Maya Lin',
  reference_code: 'PT-DEMO-01',
  created_at: '2026-12-01T08:00:00Z',
  updated_at: '2026-12-01T08:00:00Z',
}

const PLAN = {
  id: 'plan-1',
  patient_id: 'pat-1',
  physiotherapist_id: 'pt-1',
  title: 'Seated Knee Flexion & Extension — Mobility',
  exercise_type: 'seated_knee_flexion_extension',
  affected_limb: 'right',
  instructions: 'Extend smoothly and flex back under control.',
  target_repetitions: 4,
  target_rom_deg: 75.0,
  target_max_flexion_deg: 90.0,
  target_min_extension_deg: 15.0,
  target_rep_duration_s: 3.5,
  target_sessions_per_week: 5,
  clinician_notes: 'Phase 1 progression',
  status: 'active',
  created_at: '2026-12-01T08:00:00Z',
  updated_at: '2026-12-01T08:00:00Z',
}

function createAuthApiMock() {
  let currentToken: string | null = null
  const plans = [PLAN]

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()

    if (url.endsWith('/health')) {
      return new Response(JSON.stringify({ status: 'ok', service: 'KneePulse AI', version: '0.1.0', environment: 'test', timestamp: '' }), { status: 200 })
    }
    if (url.endsWith('/health/ready')) {
      return new Response(JSON.stringify({ status: 'ready', database: { ok: true, dialect: 'postgresql', latency_ms: 1.0, error: null } }), { status: 200 })
    }
    if (url.endsWith('/auth/register/patient') && method === 'POST') {
      const body = JSON.parse(String(init?.body))
      currentToken = 'tok-pat-reg'
      return new Response(
        JSON.stringify({
          access_token: currentToken,
          token_type: 'bearer',
          expires_in_seconds: 28800,
          user: {
            user_id: 'u-pat-reg',
            email: body.email,
            role: 'patient',
            actor_id: 'pat-1',
            display_name: body.display_name,
          },
        }),
        { status: 201 },
      )
    }
    if (url.endsWith('/auth/login') && method === 'POST') {
      const body = JSON.parse(String(init?.body))
      if (body.password === 'wrong') {
        return new Response(JSON.stringify({ detail: 'Invalid email or password.' }), { status: 401 })
      }
      if (body.expected_role === 'physiotherapist' && body.email.includes('patient')) {
        return new Response(JSON.stringify({ detail: 'This account cannot sign into the Physiotherapist Portal.' }), { status: 403 })
      }
      const isPhysio = body.expected_role === 'physiotherapist' || body.email.includes('physio')
      currentToken = isPhysio ? 'tok-pt' : 'tok-pat'
      return new Response(
        JSON.stringify({
          access_token: currentToken,
          token_type: 'bearer',
          expires_in_seconds: 28800,
          user: {
            user_id: isPhysio ? 'u-pt' : 'u-pat',
            email: body.email,
            role: isPhysio ? 'physiotherapist' : 'patient',
            actor_id: isPhysio ? 'pt-1' : 'pat-1',
            display_name: isPhysio ? 'Dr. Maya Lin' : 'Alice Walker',
          },
        }),
        { status: 200 },
      )
    }
    if (url.endsWith('/auth/forgot-password') && method === 'POST') {
      return new Response(
        JSON.stringify({
          status: 'accepted',
          message: 'If an account matching that email exists, password reset instructions have been issued.',
          development_note: null,
        }),
        { status: 200 },
      )
    }
    if (url.endsWith('/auth/logout') && method === 'POST') {
      currentToken = null
      return new Response(JSON.stringify({ status: 'logged_out', detail: 'Session token has been revoked.' }), { status: 200 })
    }
    if (url.endsWith('/auth/me') && method === 'GET') {
      const stored = window.localStorage.getItem('kneepulse_auth_token') || currentToken
      if (stored === 'tok-pt') {
        return new Response(JSON.stringify({ role: 'physiotherapist', actor_id: 'pt-1', user_id: 'u-pt', email: 'physio@kneepulse.dev', display_name: 'Dr. Maya Lin', subject: 'physiotherapist:pt-1', auth_enforced: true }), { status: 200 })
      }
      if (stored) {
        return new Response(JSON.stringify({ role: 'patient', actor_id: 'pat-1', user_id: 'u-pat', email: 'patient@kneepulse.dev', display_name: 'Alice Walker', subject: 'patient:pat-1', auth_enforced: true }), { status: 200 })
      }
      return new Response(JSON.stringify({ detail: 'Missing token' }), { status: 401 })
    }
    if (url.endsWith('/patients/pat-1') && method === 'GET') {
      return new Response(JSON.stringify(PATIENT), { status: 200 })
    }
    if (url.endsWith('/patients/pat-1/plans') && method === 'GET') {
      return new Response(JSON.stringify(plans), { status: 200 })
    }
    if (url.endsWith('/plans') && method === 'POST') {
      const body = JSON.parse(String(init?.body))
      const created = { ...PLAN, ...body, id: 'plan-new' }
      plans.unshift(created)
      return new Response(JSON.stringify(created), { status: 201 })
    }
    if (url.includes('/patients/pat-1/sessions')) {
      return new Response(JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }), { status: 200 })
    }
    if (url.endsWith('/patients/pat-1/baseline')) {
      return new Response(JSON.stringify({ patient_id: 'pat-1', baseline_version: 'b-0.1.0-n0', session_count: 0, is_established: false, min_sessions_required: 3, features: {} }), { status: 200 })
    }
    if (url.includes('/patients/pat-1/anomalies')) {
      return new Response(JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }), { status: 200 })
    }
    if (url.includes('/patients/pat-1/predictions')) {
      return new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), { status: 200 })
    }
    if (url.endsWith('/patients/pat-1/physiotherapists')) {
      return new Response(JSON.stringify([]), { status: 200 })
    }
    if (url.endsWith('/physiotherapists/pt-1')) {
      return new Response(JSON.stringify(PHYSIO), { status: 200 })
    }
    if (url.endsWith('/physiotherapists/pt-1/patients')) {
      return new Response(JSON.stringify([{ assignment_id: 'asg-1', assignment_status: 'active', assigned_at: '2026-12-01T08:00:00Z', patient: PATIENT }]), { status: 200 })
    }
    if (url.endsWith('/sessions') && method === 'POST') {
      return new Response(
        JSON.stringify({
          id: 'ses-live-1',
          patient_id: 'pat-1',
          device_id: null,
          exercise_plan_id: 'plan-1',
          exercise_type: 'seated_knee_flexion_extension',
          affected_limb: 'right',
          started_at: '2026-12-13T10:00:00Z',
          ended_at: null,
          data_source: 'simulator',
          status: 'active',
          notes: 'Live simulator session',
          created_at: '2026-12-13T10:00:00Z',
          updated_at: '2026-12-13T10:00:00Z',
        }),
        { status: 201 },
      )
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

describe('Role-Based Authentication, Protected Routes & Live Workflow', () => {
  it('redirects unauthenticated visitors to role-specific login and links between portals', async () => {
    createAuthApiMock()
    render(
      <MemoryRouter initialEntries={['/physio']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    await waitFor(() => expect(screen.getByText('Physiotherapist Sign In')).toBeInTheDocument())
    expect(screen.getByText(/Public self-registration is disabled/i)).toBeInTheDocument()

    // Navigate to patient login via link
    fireEvent.click(screen.getByRole('link', { name: /Patient Login/i }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Sign In to Patient Portal' })).toBeInTheDocument())

    // Test invalid credentials error & forgot password
    fireEvent.change(screen.getByLabelText('Email Address'), { target: { value: 'patient@kneepulse.dev' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'wrong' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign In to Patient Portal' }))
    await waitFor(() => expect(screen.getByText('Invalid email or password.')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: 'Forgot password?' }))
    fireEvent.click(screen.getByRole('button', { name: 'Request Password Reset' }))
    await waitFor(() => expect(screen.getByText(/password reset instructions/i)).toBeInTheDocument())
  })

  it('registers a patient, loads assigned plan, streams live WebSocket telemetry, and displays summary', async () => {
    createAuthApiMock()

    // Mock WebSocket capturing control messages and delivering genuine-structure telemetry & completion summary
    class MockWebSocket {
      static OPEN = 1
      readyState = 1
      onopen: (() => void) | null = null
      onmessage: ((ev: { data: string }) => void) | null = null
      onerror: (() => void) | null = null
      onclose: ((ev: { code: number; reason: string }) => void) | null = null

      constructor(_url: string) {
        setTimeout(() => {
          this.onopen?.()
        }, 0)
      }

      send(raw: string) {
        const msg = JSON.parse(raw)
        if (msg.action === 'start') {
          setTimeout(() => {
            this.onmessage?.({
              data: JSON.stringify({
                type: 'telemetry',
                source: 'simulator',
                scenario: 'normal',
                is_simulated: true,
                progress: 0.5,
                data: {
                  timestamp_s: 4.2,
                  elapsed_s: 4.2,
                  knee_angle_deg: 22.5,
                  knee_velocity_dps: -55.0,
                  phase: 'extension',
                  repetition_count: 2,
                  current_rep_duration_s: 3.4,
                  measured_rom_deg: 76.5,
                  max_flexion_deg: 90.0,
                  min_extension_deg: 13.5,
                  movement_speed_dps: 58.0,
                  consistency_score: 95.0,
                  data_quality: { status: 'good', dropped_pct: 0, sampling_rate_hz: 25, sample_count: 200 },
                  calibration: { is_calibrated: true, thigh_status: 'calibrated', shank_status: 'calibrated' },
                  feedback: [
                    { code: 'rep_completed', severity: 'positive', message: 'Exercise repetition completed', timestamp_s: 4.2, detail: 'Repetition 2 of 4 (ROM 76.5°)' },
                  ],
                },
              }),
            })
          }, 10)
        } else if (msg.action === 'stop') {
          this.onmessage?.({
            data: JSON.stringify({
              type: 'session_complete',
              completed_cleanly: true,
              summary: {
                session: { id: 'ses-live-1', patient_id: 'pat-1', exercise_type: 'seated_knee_flexion_extension', affected_limb: 'right', started_at: '2026-12-13T10:00:00Z', ended_at: '2026-12-13T10:00:20Z', data_source: 'simulator', status: 'completed', notes: null, created_at: '2026-12-13T10:00:00Z', updated_at: '2026-12-13T10:00:20Z' },
                plan: PLAN,
                is_simulated: true,
                duration_s: 20.0,
                total_repetitions: 4,
                average_rom_deg: 76.5,
                max_measured_rom_deg: 78.2,
                movement_consistency_score: 95.0,
                performance_score: {
                  status: 'computed',
                  overall_score: 94.2,
                  formula_summary: 'Weighted combination of ROM adherence, consistency, tempo, completion',
                  components: [
                    { name: 'rom_adherence', label: 'ROM Target Adherence', score_0_100: 100, weight: 0.35, weighted_points: 35, measured_summary: '76.5°', target_summary: '75.0°', explanation: 'Matches target.' },
                    { name: 'movement_consistency', label: 'Movement Consistency', score_0_100: 95, weight: 0.25, weighted_points: 23.8, measured_summary: '95/100', target_summary: 'Stable', explanation: 'Stable.' },
                    { name: 'tempo_consistency', label: 'Tempo & Cadence Control', score_0_100: 88, weight: 0.2, weighted_points: 17.6, measured_summary: '3.4s', target_summary: '3.5s', explanation: 'On pace.' },
                    { name: 'exercise_completion', label: 'Exercise Completion', score_0_100: 89, weight: 0.2, weighted_points: 17.8, measured_summary: '4 full reps', target_summary: '4 reps', explanation: 'Completed.' },
                  ],
                  disclaimer: 'Not a measure of medical recovery, injury severity, or clinical diagnosis.',
                  targets_used: {},
                },
                anomalies: [],
                previous_session_comparison: null,
                baseline_comparison: null,
              },
            }),
          })
        }
      }

      close() {}
    }

    vi.stubGlobal('WebSocket', MockWebSocket)

    render(
      <MemoryRouter initialEntries={['/patient/login']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Create Account' }))
    fireEvent.change(screen.getByLabelText('Full Name'), { target: { value: 'Alice Walker' } })
    fireEvent.change(screen.getByLabelText('Email Address'), { target: { value: 'alice.new@example.com' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'StrongPass123!' } })
    fireEvent.change(screen.getByLabelText('Confirm Password'), { target: { value: 'StrongPass123!' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create Patient Account' }))

    await waitFor(() =>
      expect(screen.getByText(PLAN.title)).toBeInTheDocument(),
    )

    // Navigate to live exercise session & start simulated stream
    fireEvent.click(screen.getByRole('link', { name: /Start This Plan/i }))
    await waitFor(() => expect(screen.getByText('SIMULATED DUAL-IMU STREAM')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: 'Start Session' }))
    await waitFor(() => expect(screen.getByText('22.5°')).toBeInTheDocument())
    expect(screen.getByText('Exercise repetition completed')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Stop & Finish' }))
    await waitFor(() => expect(screen.getByText('Session Summary Saved')).toBeInTheDocument())
    expect(screen.getByText('94.2 / 100')).toBeInTheDocument()

    // Logout redirects back to /patient/login
    fireEvent.click(screen.getByRole('button', { name: 'Sign Out' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Sign In to Patient Portal' })).toBeInTheDocument())
  })

  it('logs in physiotherapist, enforces patient protection, and configures exercise plan targets', async () => {
    window.localStorage.setItem('kneepulse_auth_token', 'tok-pt')
    createAuthApiMock()

    render(
      <MemoryRouter initialEntries={['/patient']}>
        <AppRoutes />
      </MemoryRouter>,
    )

    // Physiotherapist attempting patient portal is redirected cleanly to /physio
    await waitFor(() => expect(screen.getByText(/Caseload Overview · Dr. Maya Lin/)).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: 'Open Workspace' }))
    await waitFor(() => expect(screen.getByText('Exercise Plan & Targets')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: 'Exercise Plan & Targets' }))
    expect(screen.getByText('Clinician-Entered Configuration')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '+ New Plan' }))
    fireEvent.change(screen.getByLabelText('Plan Title'), { target: { value: 'Week 3 Deep Flexion' } })
    fireEvent.click(screen.getByRole('button', { name: 'Assign Exercise Plan' }))

    await waitFor(() =>
      expect(screen.getByText(/Exercise plan "Week 3 Deep Flexion" assigned to patient\./)).toBeInTheDocument(),
    )
  })
})
