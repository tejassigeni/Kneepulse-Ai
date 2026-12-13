/** Typed HTTP client for the KneePulse backend. All data comes from the API, never hardcoded. */

export const API_BASE_URL: string =
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'

export const WS_BASE_URL: string = API_BASE_URL.replace(/^http/, 'ws')

let authToken: string | null = null
let unauthorizedHandler: (() => void) | null = null

export function setAuthToken(token: string | null): void {
  authToken = token
}

export function getAuthToken(): string | null {
  return authToken
}

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler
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
    if (
      res.status === 401 &&
      authToken &&
      !path.startsWith('/auth/login') &&
      !path.startsWith('/auth/register') &&
      unauthorizedHandler
    ) {
      unauthorizedHandler()
    }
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
  exercise_plan_id?: string | null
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

export interface SessionCreate {
  patient_id: string
  device_id?: string | null
  exercise_plan_id?: string | null
  exercise_type?: 'seated_knee_flexion_extension'
  affected_limb: 'left' | 'right'
  data_source: 'simulator' | 'recorded_dataset' | 'esp32'
  notes?: string | null
}

export interface ExercisePlan {
  id: string
  patient_id: string
  physiotherapist_id: string | null
  title: string
  exercise_type: string
  affected_limb: 'left' | 'right'
  instructions: string
  target_repetitions: number
  target_rom_deg: number
  target_max_flexion_deg: number
  target_min_extension_deg: number
  target_rep_duration_s: number
  target_sessions_per_week: number
  clinician_notes: string | null
  status: 'active' | 'paused' | 'completed' | 'archived'
  created_at: string
  updated_at: string
}

export interface ExercisePlanCreate {
  patient_id: string
  physiotherapist_id?: string | null
  title: string
  exercise_type?: 'seated_knee_flexion_extension'
  affected_limb: 'left' | 'right'
  instructions: string
  target_repetitions: number
  target_rom_deg: number
  target_max_flexion_deg: number
  target_min_extension_deg: number
  target_rep_duration_s: number
  target_sessions_per_week: number
  clinician_notes?: string | null
  status?: 'active' | 'paused' | 'completed' | 'archived'
}

export type ExercisePlanUpdate = Partial<Omit<ExercisePlanCreate, 'patient_id' | 'physiotherapist_id'>>

export interface ScoreComponent {
  name: string
  label: string
  available?: boolean
  score_0_100: number | null
  weight: number
  weighted_points: number | null
  measured_summary: string
  target_summary: string
  explanation: string
}

export interface ExercisePerformanceScore {
  status: 'computed' | 'insufficient_data'
  overall_score: number | null
  category_code?: string
  category_label?: string
  category_description?: string
  config_version?: string
  formula_summary: string
  components: ScoreComponent[]
  effective_weights?: Record<string, number>
  missing_components?: string[]
  disclaimer: string
  targets_used: Record<string, unknown>
}

export interface BaselineComparisonRow {
  metric_name: string
  label: string
  unit: string
  current_value: number | null
  baseline_mean: number | null
  baseline_std: number | null
  baseline_mad: number | null
  prescribed_target: number | null
  target_range_label: string | null
  abs_diff_baseline: number | null
  pct_diff_baseline: number | null
  abs_diff_target: number | null
  pct_diff_target: number | null
  status: string
  rule_id: string
  plain_english: string
}

export interface InterpretationItem {
  rule_id: string
  metric_name: string
  title: string
  status?: string
  statement: string
  evidence: Record<string, unknown>
}

export interface PerformanceReportSnapshot {
  report_version: string
  session: {
    id: string
    patient_id: string
    exercise_type: string
    affected_limb: 'left' | 'right'
    started_at: string
    ended_at: string | null
    duration_s: number
    data_source: string
    status: string
    notes: string | null
  }
  plan: Record<string, unknown> | null
  overall_summary: {
    overall_score: number | null
    score_status: string
    category_code: string
    category_label: string
    category_description: string
    session_date: string
    affected_limb: string
    exercise_type: string
    data_source: string
    is_simulated: boolean
    duration_s: number
    total_repetitions: number
    average_rom_deg: number | null
    max_measured_rom_deg: number | null
    plain_english_assessment: string
  }
  performance_score: ExercisePerformanceScore
  baseline_comparison: {
    status: 'established' | 'building' | 'insufficient_data'
    baseline_version: string
    min_sessions_required: number
    included_session_count: number
    comparable_candidates: number
    excluded_sessions: { session_id: string; started_at: string; reason: string }[]
    baseline_note: string
    features: Record<string, FeatureBaseline>
    rows: BaselineComparisonRow[]
  }
  movement_analysis: {
    rom: Record<string, number | null>
    repetition_consistency: Record<string, number | null>
    movement_speed: Record<string, number | null>
    tempo_consistency: Record<string, number | null>
    repetition_completion: Record<string, number | null>
    phase_analysis: {
      pause_count: number
      smoothness_rms_jerk: number | null
      summary: string
    }
    data_quality: {
      status: string
      dropped_pct: number
      gap_count: number
      estimated_fs_hz: number
    }
  }
  what_went_well: InterpretationItem[]
  areas_requiring_attention: InterpretationItem[]
  ai_insights: {
    baseline_analysis: Record<string, unknown>
    anomaly_detection: {
      anomalies_count: number
      events: Record<string, unknown>[]
      explanation: string
    }
    movement_classification: {
      predicted_class: string
      confidence_pct: number | null
      class_probabilities: Record<string, number>
      model_version: string
      validation_status: string
      explanation: string
    } | null
    experimental_prediction: {
      available: boolean
      predictions: Record<string, unknown>[]
      validation_status: string
      note: string
    }
  }
  recommended_next_steps: {
    plan_guidance: string
    discussion_topics: string[]
    safety_note: string
  }
  interpretation_rules_triggered: (InterpretationItem & { section: string })[]
  clinical_safety_disclaimer: string
}

export interface PerformanceReport {
  id: string
  session_id: string
  patient_id: string
  report_version: string
  scoring_config_version: string
  baseline_version: string
  target_config_version: string
  overall_score: number | null
  score_category: string
  data_quality_status: 'good' | 'fair' | 'degraded' | 'insufficient'
  report_snapshot: PerformanceReportSnapshot
  clinician_notes: string | null
  review_status: 'unreviewed' | 'reviewed' | 'needs_follow_up'
  reviewed_by_physiotherapist_id: string | null
  reviewed_at: string | null
  generated_at: string
  created_at: string
  updated_at: string
}

export interface PerformanceReportListItem {
  id: string
  session_id: string
  patient_id: string
  report_version: string
  scoring_config_version: string
  baseline_version: string
  target_config_version: string
  overall_score: number | null
  score_category: string
  data_quality_status: 'good' | 'fair' | 'degraded' | 'insufficient'
  review_status: 'unreviewed' | 'reviewed' | 'needs_follow_up'
  clinician_notes: string | null
  generated_at: string
}

export interface LiveFeedbackEvent {
  code: string
  severity: 'info' | 'positive' | 'attention' | 'warning'
  message: string
  timestamp_s: number
  detail: string | null
}

export interface LiveTelemetrySnapshot {
  timestamp_s: number
  elapsed_s: number
  knee_angle_deg: number
  knee_velocity_dps: number
  phase: 'calibrating' | 'rest' | 'flexion' | 'extension' | 'paused'
  repetition_count: number
  current_rep_duration_s: number
  measured_rom_deg: number
  max_flexion_deg: number
  min_extension_deg: number
  movement_speed_dps: number
  consistency_score: number
  data_quality: {
    status: string
    dropped_pct: number
    sampling_rate_hz: number
    sample_count: number
  }
  calibration: {
    is_calibrated: boolean
    thigh_status: string
    shank_status: string
  }
  feedback: LiveFeedbackEvent[]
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
  performance_score?: ExercisePerformanceScore | null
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
  user_id?: string | null
  email?: string | null
  display_name?: string | null
  subject: string
  auth_enforced: boolean
}

export interface AuthUser {
  user_id: string | null
  email: string | null
  role: Role
  actor_id: string | null
  display_name: string
}

export interface AuthSessionResponse {
  access_token: string
  token_type: string
  expires_in_seconds: number
  user: AuthUser
}

export interface ForgotPasswordResponse {
  status: string
  message: string
  development_note: string | null
}

export interface SessionSummaryResponse {
  session: RehabilitationSession
  plan: ExercisePlan | null
  is_simulated: boolean
  duration_s: number
  total_repetitions: number
  average_rom_deg: number | null
  max_measured_rom_deg: number | null
  movement_consistency_score: number | null
  performance_score: ExercisePerformanceScore | null
  anomalies: AnomalyEvent[]
  previous_session_comparison: SessionComparison | null
  baseline_comparison: PatientBaseline | null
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
  create: (payload: SessionCreate) => apiPost<RehabilitationSession>('/sessions', payload),
  metrics: (id: string) => apiGet<ProcessedMetric[]>(`/sessions/${id}/metrics`),
  summary: (id: string) => apiGet<SessionSummaryResponse>(`/sessions/${id}/summary`),
  process: (id: string) => apiPost<SessionProcessResponse>(`/sessions/${id}/process`),
  detectAnomalies: (id: string) =>
    apiPost<SessionAnomalyAnalysisResponse>(`/sessions/${id}/anomalies/detect`),
  symptoms: (id: string) => apiGet<SymptomReport[]>(`/sessions/${id}/symptoms`),
  createSymptom: (id: string, payload: SymptomReportCreate) =>
    apiPost<SymptomReport>(`/sessions/${id}/symptoms`, payload),
}

export const plansApi = {
  listForPatient: (patientId: string) => apiGet<ExercisePlan[]>(`/patients/${patientId}/plans`),
  get: (planId: string) => apiGet<ExercisePlan>(`/plans/${planId}`),
  create: (payload: ExercisePlanCreate) => apiPost<ExercisePlan>('/plans', payload),
  update: (planId: string, payload: ExercisePlanUpdate) =>
    apiPatch<ExercisePlan>(`/plans/${planId}`, payload),
}

export const authApi = {
  registerPatient: (payload: { email: string; password: string; display_name: string }) =>
    apiPost<AuthSessionResponse>('/auth/register/patient', payload),
  login: (payload: {
    email: string
    password: string
    expected_role?: 'patient' | 'physiotherapist'
  }) => apiPost<AuthSessionResponse>('/auth/login', payload),
  logout: () => apiPost<{ status: string; detail: string }>('/auth/logout'),
  forgotPassword: (payload: { email: string; role: 'patient' | 'physiotherapist' }) =>
    apiPost<ForgotPasswordResponse>('/auth/forgot-password', payload),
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

export const reportsApi = {
  getForSession: (sessionId: string) =>
    apiGet<PerformanceReport>(`/sessions/${sessionId}/performance-report`),
  generateForSession: (
    sessionId: string,
    payload?: { weights?: Record<string, number>; scoring_config_version?: string },
  ) => apiPost<PerformanceReport>(`/sessions/${sessionId}/performance-report/generate`, payload),
  listForPatient: (patientId: string, limit = 50, offset = 0, sessionId?: string) => {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) })
    if (sessionId) qs.set('session_id', sessionId)
    return apiGet<PaginatedResponse<PerformanceReportListItem>>(
      `/patients/${patientId}/performance-reports?${qs.toString()}`,
    )
  },
  getById: (reportId: string) => apiGet<PerformanceReport>(`/performance-reports/${reportId}`),
  review: (
    reportId: string,
    payload: { review_status: PerformanceReport['review_status']; clinician_notes?: string | null },
  ) => apiPatch<PerformanceReport>(`/performance-reports/${reportId}/review`, payload),
}
