import { useCallback, useEffect, useState } from 'react'
import {
  ApiError,
  patientsApi,
  plansApi,
  sessionsApi,
  type AnomalyEvent,
  type ExercisePlan,
  type Patient,
  type PatientBaseline,
  type PatientPhysiotherapist,
  type PredictionResult,
  type RehabilitationSession,
  type SymptomReport,
  type SymptomReportCreate,
} from '../lib/api'
import { parseSessionMetrics, type ParsedSessionMetrics } from '../lib/metrics'

export interface PatientDashboardState {
  patients: Patient[]
  selectedPatientId: string | null
  selectedPatient: Patient | null
  setSelectedPatientId: (id: string) => void
  plans: ExercisePlan[]
  sessions: RehabilitationSession[]
  selectedSessionId: string | null
  setSelectedSessionId: (id: string) => void
  metricsBySessionId: Record<string, ParsedSessionMetrics>
  symptomsBySessionId: Record<string, SymptomReport[]>
  baseline: PatientBaseline | null
  anomalies: AnomalyEvent[]
  predictions: PredictionResult[]
  careTeam: PatientPhysiotherapist[]
  loading: boolean
  busyAction: string | null
  error: string | null
  actionMessage: string | null
  clearMessages: () => void
  refreshAll: () => Promise<void>
  updateDisplayName: (displayName: string) => Promise<void>
  processSession: (sessionId: string) => Promise<void>
  detectSessionAnomalies: (sessionId: string) => Promise<void>
  generatePredictions: () => Promise<void>
  logSymptom: (sessionId: string, payload: SymptomReportCreate) => Promise<void>
}

function errMsg(err: unknown): string {
  if (err instanceof ApiError) return err.message
  if (err instanceof Error) return err.message
  return 'Request failed'
}

export function usePatientDashboard(actorId: string | null = null): PatientDashboardState {
  const [patients, setPatients] = useState<Patient[]>([])
  const [selectedPatientId, setSelectedPatientIdState] = useState<string | null>(actorId)
  const [plans, setPlans] = useState<ExercisePlan[]>([])
  const [sessions, setSessions] = useState<RehabilitationSession[]>([])
  const [selectedSessionId, setSelectedSessionId] = useState<string | null>(null)
  const [metricsBySessionId, setMetricsBySessionId] = useState<Record<string, ParsedSessionMetrics>>({})
  const [symptomsBySessionId, setSymptomsBySessionId] = useState<Record<string, SymptomReport[]>>({})
  const [baseline, setBaseline] = useState<PatientBaseline | null>(null)
  const [anomalies, setAnomalies] = useState<AnomalyEvent[]>([])
  const [predictions, setPredictions] = useState<PredictionResult[]>([])
  const [careTeam, setCareTeam] = useState<PatientPhysiotherapist[]>([])
  const [loading, setLoading] = useState(true)
  const [busyAction, setBusyAction] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [actionMessage, setActionMessage] = useState<string | null>(null)

  const loadPatientBundle = useCallback(async (patientId: string) => {
    const [planList, sesPage, baseRes, anomPage, predPage, team] = await Promise.all([
      plansApi.listForPatient(patientId),
      patientsApi.sessions(patientId, 100, 0),
      patientsApi.baseline(patientId),
      patientsApi.anomalies(patientId, 100, 0),
      patientsApi.predictions(patientId, 50, 0),
      patientsApi.physiotherapists(patientId),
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
    setSelectedSessionId((prev) =>
      prev && orderedSessions.some((s) => s.id === prev) ? prev : (orderedSessions[0]?.id ?? null),
    )
    setMetricsBySessionId(metricsMap)
    setSymptomsBySessionId(symptomsMap)
    setBaseline(baseRes)
    setAnomalies(anomPage.items)
    setPredictions(predPage.items)
    setCareTeam(team)
  }, [])

  const refreshAll = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      let targetPatients: Patient[]
      if (actorId) {
        const single = await patientsApi.get(actorId)
        targetPatients = [single]
      } else {
        const pPage = await patientsApi.list(100, 0)
        targetPatients = pPage.items
      }
      setPatients(targetPatients)
      const targetId =
        actorId ??
        (selectedPatientId && targetPatients.some((p) => p.id === selectedPatientId)
          ? selectedPatientId
          : (targetPatients[0]?.id ?? null))
      setSelectedPatientIdState(targetId)
      if (targetId) {
        await loadPatientBundle(targetId)
      } else {
        setPlans([])
        setSessions([])
        setSelectedSessionId(null)
        setMetricsBySessionId({})
        setSymptomsBySessionId({})
        setBaseline(null)
        setAnomalies([])
        setPredictions([])
        setCareTeam([])
      }
    } catch (e) {
      setError(errMsg(e))
    } finally {
      setLoading(false)
    }
  }, [actorId, loadPatientBundle, selectedPatientId])

  useEffect(() => {
    let cancelled = false
    async function init() {
      try {
        let targetPatients: Patient[]
        if (actorId) {
          const single = await patientsApi.get(actorId)
          targetPatients = [single]
        } else {
          const pPage = await patientsApi.list(100, 0)
          targetPatients = pPage.items
        }
        if (cancelled) return
        setPatients(targetPatients)
        const firstId = actorId ?? targetPatients[0]?.id ?? null
        setSelectedPatientIdState(firstId)
        if (firstId) {
          await loadPatientBundle(firstId)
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
    }
  }, [actorId, loadPatientBundle])

  const setSelectedPatientId = useCallback(
    (id: string) => {
      setSelectedPatientIdState(id)
      setSelectedSessionId(null)
      setLoading(true)
      setError(null)
      setActionMessage(null)
      void loadPatientBundle(id)
        .catch((e) => setError(errMsg(e)))
        .finally(() => setLoading(false))
    },
    [loadPatientBundle],
  )

  const runAction = useCallback(
    async (label: string, fn: () => Promise<string | void>) => {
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
    },
    [],
  )

  const updateDisplayName = useCallback(
    async (displayName: string) => {
      if (!selectedPatientId) return
      await runAction('update-profile', async () => {
        const updated = await patientsApi.update(selectedPatientId, { display_name: displayName })
        setPatients((prev) => prev.map((p) => (p.id === updated.id ? updated : p)))
        return 'Patient profile updated.'
      })
    },
    [runAction, selectedPatientId],
  )

  const processSession = useCallback(
    async (sessionId: string) => {
      if (!selectedPatientId) return
      await runAction('process-session', async () => {
        await sessionsApi.process(sessionId)
        await loadPatientBundle(selectedPatientId)
        return 'Session kinematics processed and metrics saved.'
      })
    },
    [loadPatientBundle, runAction, selectedPatientId],
  )

  const detectSessionAnomalies = useCallback(
    async (sessionId: string) => {
      if (!selectedPatientId) return
      await runAction('detect-anomalies', async () => {
        const res = await sessionsApi.detectAnomalies(sessionId)
        await loadPatientBundle(selectedPatientId)
        return res.anomalies_detected > 0
          ? `Detected ${res.anomalies_detected} movement deviation(s) against your baseline.`
          : 'No movement deviations detected relative to your baseline.'
      })
    },
    [loadPatientBundle, runAction, selectedPatientId],
  )

  const generatePredictions = useCallback(async () => {
    if (!selectedPatientId) return
    await runAction('generate-predictions', async () => {
      const res = await patientsApi.generatePredictions(selectedPatientId)
      await loadPatientBundle(selectedPatientId)
      return `Generated ${res.predictions.length} experimental next-session forecast(s).`
    })
  }, [loadPatientBundle, runAction, selectedPatientId])

  const logSymptom = useCallback(
    async (sessionId: string, payload: SymptomReportCreate) => {
      if (!selectedPatientId) return
      await runAction('log-symptom', async () => {
        await sessionsApi.createSymptom(sessionId, payload)
        const updatedReports = await sessionsApi.symptoms(sessionId)
        setSymptomsBySessionId((prev) => ({ ...prev, [sessionId]: updatedReports }))
        return 'Symptom report saved.'
      })
    },
    [runAction, selectedPatientId],
  )

  const selectedPatient = patients.find((p) => p.id === selectedPatientId) ?? null

  return {
    patients,
    selectedPatientId,
    selectedPatient,
    setSelectedPatientId,
    plans,
    sessions,
    selectedSessionId,
    setSelectedSessionId,
    metricsBySessionId,
    symptomsBySessionId,
    baseline,
    anomalies,
    predictions,
    careTeam,
    loading,
    busyAction,
    error,
    actionMessage,
    clearMessages: () => {
      setError(null)
      setActionMessage(null)
    },
    refreshAll,
    updateDisplayName,
    processSession,
    detectSessionAnomalies,
    generatePredictions,
    logSymptom,
  }
}
