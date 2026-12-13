import { useCallback, useEffect, useState } from 'react'
import {
  ApiError,
  analyticsApi,
  authApi,
  patientsApi,
  physiotherapistsApi,
  plansApi,
  sessionsApi,
  setAuthToken,
  type AnomalyEvent,
  type ExercisePlan,
  type ExercisePlanCreate,
  type ExercisePlanUpdate,
  type Patient,
  type PatientBaseline,
  type Physiotherapist,
  type PredictionResult,
  type RehabilitationSession,
  type SessionComparison,
  type SymptomReport,
} from '../lib/api'
import { parseSessionMetrics, type ParsedSessionMetrics } from '../lib/metrics'

export interface CaseloadPatientSummary {
  patient: Patient
  assignmentStatus: string
  assignedAt: string
  sessionCount: number
  processedCount: number
  latestRom: number | null
  baselineRom: number | null
  baselineEstablished: boolean
  latestConsistency: number | null
  unreviewedAlerts: number
  lastSessionAt: string | null
}

export interface PhysioDashboardState {
  physiotherapists: Physiotherapist[]
  selectedPhysioId: string | null
  selectedPhysio: Physiotherapist | null
  setSelectedPhysioId: (id: string) => void
  caseload: CaseloadPatientSummary[]
  selectedPatientId: string | null
  selectedPatient: Patient | null
  setSelectedPatientId: (id: string) => void
  plans: ExercisePlan[]
  sessions: RehabilitationSession[]
  metricsBySessionId: Record<string, ParsedSessionMetrics>
  symptomsBySessionId: Record<string, SymptomReport[]>
  baseline: PatientBaseline | null
  anomalies: AnomalyEvent[]
  predictions: PredictionResult[]
  comparison: SessionComparison | null
  tokenIssued: boolean
  loading: boolean
  busyAction: string | null
  error: string | null
  actionMessage: string | null
  clearMessages: () => void
  refreshAll: () => Promise<void>
  createPlan: (payload: ExercisePlanCreate) => Promise<void>
  updatePlan: (planId: string, payload: ExercisePlanUpdate) => Promise<void>
  reviewAnomaly: (anomalyId: string, reviewStatus: AnomalyEvent['review_status']) => Promise<void>
  compareSessions: (sessionAId: string, sessionBId: string) => Promise<void>
  processSession: (sessionId: string) => Promise<void>
  detectSessionAnomalies: (sessionId: string) => Promise<void>
  generatePredictions: () => Promise<void>
}

function errMsg(err: unknown): string {
  if (err instanceof ApiError) return err.message
  if (err instanceof Error) return err.message
  return 'Request failed'
}

export function usePhysioDashboard(actorId: string | null = null): PhysioDashboardState {
  const [physiotherapists, setPhysiotherapists] = useState<Physiotherapist[]>([])
  const [selectedPhysioId, setSelectedPhysioIdState] = useState<string | null>(actorId)
  const [caseload, setCaseload] = useState<CaseloadPatientSummary[]>([])
  const [selectedPatientId, setSelectedPatientIdState] = useState<string | null>(null)
  const [plans, setPlans] = useState<ExercisePlan[]>([])
  const [sessions, setSessions] = useState<RehabilitationSession[]>([])
  const [metricsBySessionId, setMetricsBySessionId] = useState<Record<string, ParsedSessionMetrics>>({})
  const [symptomsBySessionId, setSymptomsBySessionId] = useState<Record<string, SymptomReport[]>>({})
  const [baseline, setBaseline] = useState<PatientBaseline | null>(null)
  const [anomalies, setAnomalies] = useState<AnomalyEvent[]>([])
  const [predictions, setPredictions] = useState<PredictionResult[]>([])
  const [comparison, setComparison] = useState<SessionComparison | null>(null)
  const [tokenIssued, setTokenIssued] = useState(Boolean(actorId))
  const [loading, setLoading] = useState(true)
  const [busyAction, setBusyAction] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [actionMessage, setActionMessage] = useState<string | null>(null)

  const loadPatientDetail = useCallback(async (patientId: string) => {
    const [planList, sesPage, baseRes, anomPage, predPage] = await Promise.all([
      plansApi.listForPatient(patientId),
      patientsApi.sessions(patientId, 100, 0),
      patientsApi.baseline(patientId),
      patientsApi.anomalies(patientId, 100, 0),
      patientsApi.predictions(patientId, 50, 0),
    ])

    const orderedSessions = [...sesPage.items].sort(
      (a, b) => new Date(b.started_at).getTime() - new Date(a.started_at).getTime(),
    )

    const sessionPairs = await Promise.all(
      orderedSessions.map(async (ses) => {
        const [mRows, sRows] = await Promise.all([
          sessionsApi.metrics(ses.id),
          sessionsApi.symptoms(ses.id),
        ])
        return { id: ses.id, parsed: parseSessionMetrics(mRows), symptoms: sRows }
      }),
    )

    const metricsMap: Record<string, ParsedSessionMetrics> = {}
    const symptomsMap: Record<string, SymptomReport[]> = {}
    for (const entry of sessionPairs) {
      metricsMap[entry.id] = entry.parsed
      symptomsMap[entry.id] = entry.symptoms
    }

    setPlans(planList)
    setSessions(orderedSessions)
    setMetricsBySessionId(metricsMap)
    setSymptomsBySessionId(symptomsMap)
    setBaseline(baseRes)
    setAnomalies(anomPage.items)
    setPredictions(predPage.items)
    setComparison(null)
  }, [])

  const loadPhysioBundle = useCallback(
    async (physioId: string, preferredPatientId?: string | null) => {
      if (!actorId) {
        const tok = await authApi.issueToken('physiotherapist', physioId)
        setAuthToken(tok.access_token)
      }
      setTokenIssued(true)

      const assigned = await physiotherapistsApi.patients(physioId)
      const summaries = await Promise.all(
        assigned.map(async (entry) => {
          const pid = entry.patient.id
          const [sesPage, baseRes, anomPage] = await Promise.all([
            patientsApi.sessions(pid, 100, 0),
            patientsApi.baseline(pid),
            patientsApi.anomalies(pid, 100, 0),
          ])
          const sorted = [...sesPage.items].sort(
            (a, b) => new Date(b.started_at).getTime() - new Date(a.started_at).getTime(),
          )
          let latestRom: number | null = null
          let latestConsistency: number | null = null
          let processedCount = 0
          for (const s of sorted) {
            const mRows = await sessionsApi.metrics(s.id)
            const parsed = parseSessionMetrics(mRows)
            if (parsed.isProcessed) {
              processedCount += 1
              if (latestRom === null) {
                latestRom = parsed.summary['overall_rom_deg'] ?? null
                latestConsistency = parsed.summary['consistency_score'] ?? null
              }
            }
          }
          return {
            patient: entry.patient,
            assignmentStatus: entry.assignment_status,
            assignedAt: entry.assigned_at,
            sessionCount: sesPage.total,
            processedCount,
            latestRom,
            baselineRom: baseRes.features['overall_rom_deg']?.median ?? null,
            baselineEstablished: baseRes.is_established,
            latestConsistency,
            unreviewedAlerts: anomPage.items.filter((a) => a.review_status === 'unreviewed').length,
            lastSessionAt: sorted[0]?.started_at ?? null,
          } satisfies CaseloadPatientSummary
        }),
      )

      setCaseload(summaries)
      const targetPid =
        preferredPatientId && summaries.some((s) => s.patient.id === preferredPatientId)
          ? preferredPatientId
          : (summaries[0]?.patient.id ?? null)
      setSelectedPatientIdState(targetPid)
      if (targetPid) {
        await loadPatientDetail(targetPid)
      } else {
        setPlans([])
        setSessions([])
        setMetricsBySessionId({})
        setSymptomsBySessionId({})
        setBaseline(null)
        setAnomalies([])
        setPredictions([])
      }
    },
    [actorId, loadPatientDetail],
  )

  useEffect(() => {
    let cancelled = false
    async function init() {
      try {
        if (actorId) {
          const singlePt = await physiotherapistsApi.get(actorId)
          if (cancelled) return
          setPhysiotherapists([singlePt])
          setSelectedPhysioIdState(singlePt.id)
          await loadPhysioBundle(singlePt.id, null)
        } else {
          setAuthToken(null)
          const ptPage = await physiotherapistsApi.list(100, 0)
          if (cancelled) return
          setPhysiotherapists(ptPage.items)
          const firstId = ptPage.items[0]?.id ?? null
          setSelectedPhysioIdState(firstId)
          if (firstId) {
            await loadPhysioBundle(firstId, null)
          }
        }
      } catch (e) {
        if (!cancelled) setError(errMsg(e))
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    void init()
    return () => {
      cancelled = true
      if (!actorId) setAuthToken(null)
    }
  }, [actorId, loadPhysioBundle])

  const refreshAll = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      if (actorId) {
        const singlePt = await physiotherapistsApi.get(actorId)
        setPhysiotherapists([singlePt])
        setSelectedPhysioIdState(singlePt.id)
        await loadPhysioBundle(singlePt.id, selectedPatientId)
      } else {
        setAuthToken(null)
        const ptPage = await physiotherapistsApi.list(100, 0)
        setPhysiotherapists(ptPage.items)
        const targetPt =
          selectedPhysioId && ptPage.items.some((p) => p.id === selectedPhysioId)
            ? selectedPhysioId
            : (ptPage.items[0]?.id ?? null)
        setSelectedPhysioIdState(targetPt)
        if (targetPt) {
          await loadPhysioBundle(targetPt, selectedPatientId)
        }
      }
    } catch (e) {
      setError(errMsg(e))
    } finally {
      setLoading(false)
    }
  }, [actorId, loadPhysioBundle, selectedPatientId, selectedPhysioId])

  const setSelectedPhysioId = useCallback(
    (id: string) => {
      setSelectedPhysioIdState(id)
      setLoading(true)
      setError(null)
      setActionMessage(null)
      void loadPhysioBundle(id, null)
        .catch((e) => setError(errMsg(e)))
        .finally(() => setLoading(false))
    },
    [loadPhysioBundle],
  )

  const setSelectedPatientId = useCallback(
    (id: string) => {
      setSelectedPatientIdState(id)
      setLoading(true)
      setError(null)
      setActionMessage(null)
      void loadPatientDetail(id)
        .catch((e) => setError(errMsg(e)))
        .finally(() => setLoading(false))
    },
    [loadPatientDetail],
  )

  const runAction = useCallback(async (label: string, fn: () => Promise<string | void>) => {
    setBusyAction(label)
    setError(null)
    setActionMessage(null)
    try {
      const msg = await fn()
      if (msg) setActionMessage(msg)
    } catch (e) {
      setError(errMsg(e))
    } finally {
      setBusyAction(null)
    }
  }, [])

  const reviewAnomaly = useCallback(
    async (anomalyId: string, reviewStatus: AnomalyEvent['review_status']) => {
      await runAction('review-anomaly', async () => {
        const updated = await analyticsApi.reviewAnomaly(anomalyId, reviewStatus)
        setAnomalies((prev) => prev.map((a) => (a.id === updated.id ? updated : a)))
        setCaseload((prev) =>
          prev.map((row) =>
            row.patient.id === updated.patient_id
              ? {
                  ...row,
                  unreviewedAlerts: anomalies.filter((a) =>
                    a.id === updated.id ? updated.review_status === 'unreviewed' : a.review_status === 'unreviewed',
                  ).length,
                }
              : row,
          ),
        )
        return `Anomaly marked as ${reviewStatus}.`
      })
    },
    [anomalies, runAction],
  )

  const compareSessions = useCallback(
    async (sessionAId: string, sessionBId: string) => {
      await runAction('compare-sessions', async () => {
        const comp = await analyticsApi.compareSessions(sessionAId, sessionBId)
        setComparison(comp)
      })
    },
    [runAction],
  )

  const processSession = useCallback(
    async (sessionId: string) => {
      if (!selectedPhysioId || !selectedPatientId) return
      await runAction('process-session', async () => {
        await sessionsApi.process(sessionId)
        await loadPhysioBundle(selectedPhysioId, selectedPatientId)
        return 'Session processed and metrics updated.'
      })
    },
    [loadPhysioBundle, runAction, selectedPatientId, selectedPhysioId],
  )

  const detectSessionAnomalies = useCallback(
    async (sessionId: string) => {
      if (!selectedPhysioId || !selectedPatientId) return
      await runAction('detect-anomalies', async () => {
        const res = await sessionsApi.detectAnomalies(sessionId)
        await loadPhysioBundle(selectedPhysioId, selectedPatientId)
        return `Anomaly analysis complete: ${res.anomalies_detected} event(s) flagged.`
      })
    },
    [loadPhysioBundle, runAction, selectedPatientId, selectedPhysioId],
  )

  const generatePredictions = useCallback(async () => {
    if (!selectedPatientId) return
    await runAction('generate-predictions', async () => {
      const res = await patientsApi.generatePredictions(selectedPatientId)
      await loadPatientDetail(selectedPatientId)
      return `Generated ${res.predictions.length} experimental prediction(s).`
    })
  }, [loadPatientDetail, runAction, selectedPatientId])

  const createPlan = useCallback(
    async (payload: ExercisePlanCreate) => {
      await runAction('save-plan', async () => {
        const created = await plansApi.create(payload)
        setPlans((prev) => [created, ...prev])
        return `Exercise plan "${created.title}" assigned to patient.`
      })
    },
    [runAction],
  )

  const updatePlan = useCallback(
    async (planId: string, payload: ExercisePlanUpdate) => {
      await runAction('save-plan', async () => {
        const updated = await plansApi.update(planId, payload)
        setPlans((prev) => prev.map((p) => (p.id === updated.id ? updated : p)))
        return `Exercise plan "${updated.title}" updated.`
      })
    },
    [runAction],
  )

  const selectedPhysio = physiotherapists.find((p) => p.id === selectedPhysioId) ?? null
  const selectedPatient = caseload.find((c) => c.patient.id === selectedPatientId)?.patient ?? null

  return {
    physiotherapists,
    selectedPhysioId,
    selectedPhysio,
    setSelectedPhysioId,
    caseload,
    selectedPatientId,
    selectedPatient,
    setSelectedPatientId,
    plans,
    sessions,
    metricsBySessionId,
    symptomsBySessionId,
    baseline,
    anomalies,
    predictions,
    comparison,
    tokenIssued,
    loading,
    busyAction,
    error,
    actionMessage,
    clearMessages: () => {
      setError(null)
      setActionMessage(null)
    },
    refreshAll,
    createPlan,
    updatePlan,
    reviewAnomaly,
    compareSessions,
    processSession,
    detectSessionAnomalies,
    generatePredictions,
  }
}
