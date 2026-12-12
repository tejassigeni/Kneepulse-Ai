/** Typed HTTP client for the KneePulse backend. All data comes from the API, never hardcoded. */

export const API_BASE_URL: string =
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'

export class ApiError extends Error {
  status: number
  body: unknown
  constructor(status: number, body: unknown, message?: string) {
    super(message ?? `API request failed with status ${status}`)
    this.status = status
    this.body = body
  }
}

export async function apiGet<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: { Accept: 'application/json', ...(init?.headers ?? {}) },
  })
  const body = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(res.status, body)
  return body as T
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

export const healthApi = {
  health: () => apiGet<HealthResponse>('/health'),
  readiness: async (): Promise<ReadinessResponse> => {
    try {
      return await apiGet<ReadinessResponse>('/health/ready')
    } catch (e) {
      // 503 still carries a structured readiness body
      if (e instanceof ApiError && e.status === 503 && e.body) return e.body as ReadinessResponse
      throw e
    }
  },
}
