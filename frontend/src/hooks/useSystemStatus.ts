import { useCallback, useEffect, useState } from 'react'
import { healthApi, type HealthResponse, type ReadinessResponse } from '../lib/api'

export interface SystemStatus {
  loading: boolean
  health: HealthResponse | null
  readiness: ReadinessResponse | null
  error: string | null
  refresh: () => void
}

export function useSystemStatus(pollMs = 15000): SystemStatus {
  const [loading, setLoading] = useState(true)
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    try {
      const [h, r] = await Promise.all([healthApi.health(), healthApi.readiness()])
      setHealth(h)
      setReadiness(r)
      setError(null)
    } catch (e) {
      setHealth(null)
      setReadiness(null)
      setError(e instanceof Error ? e.message : 'Backend unreachable')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
    const id = setInterval(() => void refresh(), pollMs)
    return () => clearInterval(id)
  }, [refresh, pollMs])

  return { loading, health, readiness, error, refresh: () => void refresh() }
}
