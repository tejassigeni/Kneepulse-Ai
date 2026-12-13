/** Typed HTTP client for the KneePulse backend. All data comes from the API, never hardcoded. */

export const API_BASE_URL: string =
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'

let authToken: string | null = null

export function setAuthToken(token: string | null): void {
  authToken = token
}

export function getAuthToken(): string | null {
  return authToken
}

export class ApiError extends Error {
  status: number
  body: unknown
  constructor(status: number, body: unknown, message?: string) {
    super(message ?? `API request failed with status ${status}`)
    this.status = status
    this.body = body
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      Accept: 'application/json',
      ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}),
      ...(init?.headers ?? {}),
    },
  })
  const body = await res.json().catch(() => null)
  if (!res.ok) {
    const detail =
      body && typeof body === 'object' && 'detail' in body && typeof body.detail === 'string'
        ? body.detail
        : undefined
    throw new ApiError(res.status, body, detail)
  }
  return body as T
}

export async function apiGet<T>(path: string, init?: RequestInit): Promise<T> {
  return requestJson<T>(path, init)
}

export async function apiPost<T>(path: string, body?: unknown, init?: RequestInit): Promise<T> {
  return requestJson<T>(path, {
    ...init,
    method: 'POST',
    headers: {
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...(init?.headers ?? {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
}

export async function apiPatch<T>(path: string, body: unknown, init?: RequestInit): Promise<T> {
  return requestJson<T>(path, {
    ...init,
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    body: JSON.stringify(body),
  })
}

export interface HealthResponse {
  status: string
  service: string
  version: string
  environment: string
  timestamp: string
}

export interface ReadinessResponse {
  status: 'ready' | 'unavailable'
  database: { ok: boolean; dialect: string; latency_ms: number | null; error: string | null }
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export interface Patient {
  id: string
  patient_code: string
  display_name: string
  created_at: string
  updated_at: string
}

export interface Physiotherapist {
  id: string
  display_name: string
  reference_code: string | null
  created_at: string
  updated_at: string
}

export interface PatientPhysiotherapist {
  assignment_id: string
  assignment_status: 'active' | 'inactive' | 'completed'
  assigned_at: string
  physiotherapist: Physiotherapist
}

export interface RehabilitationSession {
  id: string
  patient_id: string
  device_id: string | null
  exercise_type: string
  affected_limb: 'left' | 'right'
  started_at: string
  ended_at: string | null
  data_source: 'simulator' | 'recorded_dataset' | 'esp32'
  status: 'active' | 'completed' | 'cancelled'
  notes: string | null
  created_at: string
  updated_at: string
}

export interface ProcessedMetric {
  id: string
  session_id: string
  metric_name: string
  metric_value: number
  unit: string
  measurement_window: string
  algorithm_version: string
  calculated_at: string
  metadata: Record<string, unknown> | null
}

export interface SessionProcessResponse {
  session_id: string
  limb_side: 'left' | 'right'
  algorithm_version: string
  validation: Record<string, unknown>
  thigh_calibration: Record<string, unknown>
  shank_calibration: Record<string, unknown>
  repetitions: Record<string, unknown>[]
  summary_metrics: Record<string, number>
  metrics: ProcessedMetric[]
}

export interface FeatureBaseline {
  mean: number
  std: number
  median: number
  mad_scale: number
  min_val: number
  max_val: number
  count: number
}

export interface PatientBaseline {
  patient_id: string
  baseline_version: string
  session_count: number
  is_established: boolean
  min_sessions_required: number
  features: Record<string, FeatureBaseline>
}

export interface AnomalyEvent {
  id: string
  patient_id: string
  session_id: string
  anomaly_type: string
  severity: 'low' | 'medium' | 'high' | 'critical'
  detection_score: number
  event_timestamp: string
  baseline_version: string
  model_version: string
  supporting_evidence: Record<string, unknown>
  review_status: 'unreviewed' | 'acknowledged' | 'confirmed' | 'dismissed'
  created_at: string
}

export interface SessionAnomalyAnalysisResponse {
  session_id: string
  patient_id: string
  baseline_version: string
  baseline_established: boolean
  anomalies_detected: number
  anomalies: AnomalyEvent[]
}

export interface PredictionResult {
  id: string
  patient_id: string
  session_id: string | null
  predicted_metric: string
  prediction_horizon: string
  predicted_value: number
  unit: string
  confidence_interval_low: number | null
  confidence_interval_high: number | null
  model_version: string
  generated_at: string
  input_summary: Record<string, unknown>
  validation_status: 'experimental' | 'retrospective_eval' | 'validated'
}

export interface PredictionGenerationResponse {
  patient_id: string
  latest_session_id: string
  validation_status: 'experimental' | 'retrospective_eval' | 'validated'
  disclaimer: string
  predictions: PredictionResult[]
}

export interface SymptomReport {
  id: string
  session_id: string
  pain_score: number
  stiffness_score: number
  swelling_reported: boolean
  notes: string | null
  submitted_at: string
}

export interface SymptomReportCreate {
  pain_score: number
  stiffness_score: number
  swelling_reported: boolean
  notes?: string | null
}

export type Role = 'patient' | 'physiotherapist' | 'admin'

export interface TokenResponse {
  access_token: string
  token_type: string
  role: Role
  actor_id: string | null
  expires_in_seconds: number
}

export interface PrincipalInfo {
  role: Role
  actor_id: string | null
  subject: string
  auth_enforced: boolean
}

export interface PhysiotherapistPatient {
  assignment_id: string
  assignment_status: 'active' | 'inactive' | 'completed'
  assigned_at: string
  patient: Patient
}

export interface SessionMetricDelta {
  metric_name: string
  session_a_value: number
  session_b_value: number
  delta: number
  pct_change: number | null
}

export interface SessionComparison {
  session_a_id: string
  session_b_id: string
  patient_id: string
  deltas: SessionMetricDelta[]
  summary: Record<string, unknown>
}

export const healthApi = {
  health: () => apiGet<HealthResponse>('/health'),
  readiness: async (): Promise<ReadinessResponse> => {
    try {
      return await apiGet<ReadinessResponse>('/health/ready')
    } catch (e) {
      if (e instanceof ApiError && e.status === 503 && e.body) return e.body as ReadinessResponse
      throw e
    }
  },
}

export const patientsApi = {
  list: (limit = 100, offset = 0) =>
    apiGet<PaginatedResponse<Patient>>(`/patients?limit=${limit}&offset=${offset}`),
  get: (id: string) => apiGet<Patient>(`/patients/${id}`),
  update: (id: string, payload: { display_name: string }) =>
    apiPatch<Patient>(`/patients/${id}`, payload),
  physiotherapists: (id: string) =>
    apiGet<PatientPhysiotherapist[]>(`/patients/${id}/physiotherapists`),
  sessions: (id: string, limit = 100, offset = 0) =>
    apiGet<PaginatedResponse<RehabilitationSession>>(
      `/patients/${id}/sessions?limit=${limit}&offset=${offset}`,
    ),
  baseline: (id: string) => apiGet<PatientBaseline>(`/patients/${id}/baseline`),
  anomalies: (id: string, limit = 100, offset = 0) =>
    apiGet<PaginatedResponse<AnomalyEvent>>(`/patients/${id}/anomalies?limit=${limit}&offset=${offset}`),
  predictions: (id: string, limit = 50, offset = 0) =>
    apiGet<PaginatedResponse<PredictionResult>>(
      `/patients/${id}/predictions?limit=${limit}&offset=${offset}`,
    ),
  generatePredictions: (id: string) =>
    apiPost<PredictionGenerationResponse>(`/patients/${id}/predictions/generate`),
}

export const sessionsApi = {
  metrics: (id: string) => apiGet<ProcessedMetric[]>(`/sessions/${id}/metrics`),
  process: (id: string) => apiPost<SessionProcessResponse>(`/sessions/${id}/process`),
  detectAnomalies: (id: string) =>
    apiPost<SessionAnomalyAnalysisResponse>(`/sessions/${id}/anomalies/detect`),
  symptoms: (id: string) => apiGet<SymptomReport[]>(`/sessions/${id}/symptoms`),
  createSymptom: (id: string, payload: SymptomReportCreate) =>
    apiPost<SymptomReport>(`/sessions/${id}/symptoms`, payload),
}

export const authApi = {
  issueToken: (role: Role, actorId?: string | null) =>
    apiPost<TokenResponse>('/auth/token', { role, actor_id: actorId ?? null }),
  me: () => apiGet<PrincipalInfo>('/auth/me'),
}

export const physiotherapistsApi = {
  list: (limit = 100, offset = 0) =>
    apiGet<PaginatedResponse<Physiotherapist>>(`/physiotherapists?limit=${limit}&offset=${offset}`),
  get: (id: string) => apiGet<Physiotherapist>(`/physiotherapists/${id}`),
  patients: (id: string) => apiGet<PhysiotherapistPatient[]>(`/physiotherapists/${id}/patients`),
}

export const analyticsApi = {
  compareSessions: (sessionAId: string, sessionBId: string) =>
    apiGet<SessionComparison>(`/sessions/${sessionAId}/compare/${sessionBId}`),
  reviewAnomaly: (anomalyId: string, reviewStatus: AnomalyEvent['review_status']) =>
    apiPatch<AnomalyEvent>(`/anomalies/${anomalyId}/review`, { review_status: reviewStatus }),
}
