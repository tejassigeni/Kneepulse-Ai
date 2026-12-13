import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { SessionSummaryView } from '../components/SessionSummaryView'
import { useAuth } from '../context/AuthContext'
import type { PatientDashboardState } from '../hooks/usePatientDashboard'
import {
  sessionsApi,
  WS_BASE_URL,
  type ExercisePlan,
  type LiveFeedbackEvent,
  type LiveTelemetrySnapshot,
  type SessionSummaryResponse,
} from '../lib/api'

type LiveState = 'idle' | 'connecting' | 'running' | 'paused' | 'finalizing' | 'completed' | 'error'

interface ChartPoint {
  time_s: number
  knee_angle_deg: number
  knee_velocity_dps: number
}

const SCENARIO_OPTIONS = [
  { id: 'normal', label: 'Normal Steady Mobility (Simulated)' },
  { id: 'reduced_rom', label: 'Reduced Range of Motion (Simulated)' },
  { id: 'variable_speed', label: 'Variable Movement Speed (Simulated)' },
  { id: 'inconsistent', label: 'Inconsistent Repetition Control (Simulated)' },
  { id: 'pauses', label: 'Pauses & Interruptions (Simulated)' },
  { id: 'sensor_noise', label: 'Elevated Sensor Noise (Simulated)' },
] as const

const FEEDBACK_STYLE: Record<LiveFeedbackEvent['severity'], string> = {
  positive: 'border-emerald-200 bg-emerald-50 text-emerald-900',
  info: 'border-brand-100 bg-brand-50 text-brand-900',
  attention: 'border-amber-200 bg-amber-50 text-amber-900',
  warning: 'border-rose-200 bg-rose-50 text-rose-900',
}

function formatTimer(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds))
  const m = Math.floor(s / 60)
  const rem = s % 60
  return `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`
}

export function LiveSessionPage({ state }: { state: PatientDashboardState }) {
  const { token } = useAuth()
  const [searchParams] = useSearchParams()
  const requestedPlanId = searchParams.get('planId')

  const { selectedPatient, plans, refreshAll } = state
  const activePlans = useMemo(() => plans.filter((p) => p.status === 'active'), [plans])

  const [selectedPlanId, setSelectedPlanId] = useState<string>('')
  const effectivePlan: ExercisePlan | null = useMemo(() => {
    const chosenId = selectedPlanId || requestedPlanId
    if (chosenId) {
      const match = plans.find((p) => p.id === chosenId)
      if (match) return match
    }
    return activePlans[0] ?? plans[0] ?? null
  }, [activePlans, plans, requestedPlanId, selectedPlanId])

  const [source, setSource] = useState<'simulator' | 'recorded_dataset'>('simulator')
  const [scenario, setScenario] = useState<string>('normal')
  const [repetitions, setRepetitions] = useState<number>(6)
  const [speedMultiplier, setSpeedMultiplier] = useState<number>(2.0)

  const [liveState, setLiveState] = useState<LiveState>('idle')
  const [wsError, setWsError] = useState<string | null>(null)
  const [elapsedSeconds, setElapsedSeconds] = useState<number>(0)
  const [progress, setProgress] = useState<number>(0)
  const [telemetry, setTelemetry] = useState<LiveTelemetrySnapshot | null>(null)
  const [chartData, setChartData] = useState<ChartPoint[]>([])
  const [feedbackFeed, setFeedbackFeed] = useState<LiveFeedbackEvent[]>([])
  const [summary, setSummary] = useState<SessionSummaryResponse | null>(null)

  const wsRef = useRef<WebSocket | null>(null)

  useEffect(() => {
    if (liveState !== 'running') return
    const timer = window.setInterval(() => {
      setElapsedSeconds((prev) => prev + 1)
    }, 1000)
    return () => window.clearInterval(timer)
  }, [liveState])

  useEffect(() => {
    return () => {
      if (wsRef.current && wsRef.current.readyState <= WebSocket.OPEN) {
        wsRef.current.close()
      }
    }
  }, [])

  async function startSession() {
    if (!selectedPatient) return
    setWsError(null)
    setSummary(null)
    setTelemetry(null)
    setChartData([])
    setFeedbackFeed([])
    setElapsedSeconds(0)
    setProgress(0)
    setLiveState('connecting')

    try {
      const created = await sessionsApi.create({
        patient_id: selectedPatient.id,
        exercise_plan_id: effectivePlan?.id ?? null,
        exercise_type: 'seated_knee_flexion_extension',
        affected_limb: effectivePlan?.affected_limb ?? 'right',
        data_source: source,
        notes: `Live ${source} session (${scenario})`,
      })

      const tokenParam = token ? `?token=${encodeURIComponent(token)}` : ''
      const ws = new WebSocket(`${WS_BASE_URL}/ws/sessions/${created.id}/live${tokenParam}`)
      wsRef.current = ws

      ws.onopen = () => {
        setLiveState('running')
        ws.send(
          JSON.stringify({
            action: 'start',
            source,
            scenario,
            sampling_rate_hz: 25.0,
            repetitions: effectivePlan?.target_repetitions ?? repetitions,
            speed_multiplier: speedMultiplier,
          }),
        )
      }

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(String(event.data)) as Record<string, unknown>
          if (msg.type === 'telemetry') {
            const snap = msg.data as LiveTelemetrySnapshot
            setTelemetry(snap)
            setProgress(Number(msg.progress ?? 0))
            setChartData((prev) => {
              const next = [
                ...prev,
                {
                  time_s: Number(snap.timestamp_s.toFixed(2)),
                  knee_angle_deg: snap.knee_angle_deg,
                  knee_velocity_dps: snap.knee_velocity_dps,
                },
              ]
              return next.length > 180 ? next.slice(-180) : next
            })
            if (Array.isArray(snap.feedback) && snap.feedback.length > 0) {
              setFeedbackFeed((prev) => [...snap.feedback, ...prev].slice(0, 25))
            }
          } else if (msg.type === 'status' && msg.state === 'paused') {
            setLiveState('paused')
          } else if (msg.type === 'session_complete') {
            const finalEv = msg.final_feedback as LiveFeedbackEvent | undefined
            if (finalEv) {
              setFeedbackFeed((prev) => [finalEv, ...prev].slice(0, 25))
            }
            const sum = msg.summary as SessionSummaryResponse | null
            if (sum) {
              setSummary(sum)
              setLiveState('completed')
              void refreshAll()
            } else {
              setWsError(String(msg.warning ?? 'Session ended before completion metrics were generated.'))
              setLiveState('idle')
            }
          }
        } catch {
          // Ignore non-JSON control messages
        }
      }

      ws.onerror = () => {
        setWsError('Live WebSocket connection encountered an error. Check backend availability.')
        setLiveState('error')
      }

      ws.onclose = (ev) => {
        if (ev.code !== 1000 && ev.code !== 1005) {
          setWsError(ev.reason || `Live stream closed (code ${ev.code}).`)
        }
      }
    } catch (err) {
      setWsError(err instanceof Error ? err.message : 'Unable to start live session.')
      setLiveState('error')
    }
  }

  function sendControl(action: 'pause' | 'resume' | 'stop') {
    const ws = wsRef.current
    if (!ws || ws.readyState !== WebSocket.OPEN) return
    ws.send(JSON.stringify({ action }))
    if (action === 'pause') setLiveState('paused')
    if (action === 'resume') setLiveState('running')
    if (action === 'stop') setLiveState('finalizing')
  }

  function resetToSetup() {
    setSummary(null)
    setTelemetry(null)
    setChartData([])
    setFeedbackFeed([])
    setWsError(null)
    setLiveState('idle')
  }

  const targetReps = effectivePlan?.target_repetitions ?? repetitions
  const targetRom = effectivePlan?.target_rom_deg ?? 80

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              Live Exercise Session
            </h1>
            <span className="rounded-full bg-amber-100 px-3 py-0.5 text-xs font-semibold text-amber-800">
              {source === 'simulator'
                ? 'SIMULATED DUAL-IMU STREAM'
                : 'RECORDED DATASET STREAM'}
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            Real-time knee kinematics, movement guidance, and calibration telemetry streamed through
            the signal-processing pipeline
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 shadow-2xs">
          <span
            className={`h-2.5 w-2.5 rounded-full ${
              liveState === 'running'
                ? 'bg-emerald-500'
                : liveState === 'paused'
                  ? 'bg-amber-500'
                  : liveState === 'error'
                    ? 'bg-rose-500'
                    : 'bg-slate-400'
            }`}
            aria-hidden
          />
          <span className="text-xs font-semibold uppercase text-slate-700">
            Status: {liveState}
          </span>
          <span className="mx-1 text-slate-300">|</span>
          <span className="font-mono text-sm font-bold text-slate-900" data-testid="live-timer">
            {formatTimer(telemetry?.elapsed_s ?? elapsedSeconds)}
          </span>
        </div>
      </div>

      {wsError && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          {wsError}
        </div>
      )}

      {summary ? (
        <SessionSummaryView summary={summary} onStartAnother={resetToSetup} />
      ) : (
        <>
          <div className="grid gap-6 lg:grid-cols-3">
            {/* Assigned Plan & Instructions */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs lg:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-slate-900">
                  Exercise Selection &amp; Physiotherapist Instructions
                </h2>
                <span className="rounded-full bg-teal-50 px-2.5 py-0.5 text-[11px] font-medium text-teal-800">
                  Clinician Plan
                </span>
              </div>

              {plans.length > 0 && (
                <div className="mt-3">
                  <label htmlFor="live-plan-select" className="block text-xs font-medium text-slate-500">
                    Assigned Plan
                  </label>
                  <select
                    id="live-plan-select"
                    value={effectivePlan?.id ?? ''}
                    disabled={liveState === 'running' || liveState === 'paused'}
                    onChange={(e) => setSelectedPlanId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-brand-500 focus:outline-none"
                  >
                    {plans.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.title} ({p.affected_limb} limb · {p.status})
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div className="mt-3 rounded-xl bg-slate-50 p-4 text-xs leading-relaxed text-slate-700">
                {effectivePlan?.instructions ??
                  'Seated Knee Flexion & Extension: sit comfortably with thigh supported, extend knee smoothly, pause briefly without hyperextending, and flex back smoothly.'}
              </div>

              <div className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                <div className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2">
                  <div className="text-[11px] text-slate-500">Target ROM</div>
                  <div className="font-semibold text-slate-900">{targetRom}°</div>
                </div>
                <div className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2">
                  <div className="text-[11px] text-slate-500">Target Reps</div>
                  <div className="font-semibold text-slate-900">{targetReps}</div>
                </div>
                <div className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2">
                  <div className="text-[11px] text-slate-500">Target Tempo</div>
                  <div className="font-semibold text-slate-900">
                    {effectivePlan?.target_rep_duration_s ?? 3.5}s/rep
                  </div>
                </div>
                <div className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2">
                  <div className="text-[11px] text-slate-500">Target Limb</div>
                  <div className="font-semibold capitalize text-slate-900">
                    {effectivePlan?.affected_limb ?? 'right'}
                  </div>
                </div>
              </div>
            </section>

            {/* Session Controls & Simulator Stream Config */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
              <h2 className="text-sm font-semibold text-slate-900">Stream Source &amp; Controls</h2>

              <div className="mt-3 space-y-3">
                <div>
                  <label htmlFor="live-source" className="block text-xs font-medium text-slate-600">
                    Sensor Data Source
                  </label>
                  <select
                    id="live-source"
                    value={source}
                    disabled={liveState === 'running' || liveState === 'paused'}
                    onChange={(e) =>
                      setSource(e.target.value as 'simulator' | 'recorded_dataset')
                    }
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-800"
                  >
                    <option value="simulator">Two-IMU Sensor Simulator (25 Hz)</option>
                    <option value="recorded_dataset">Recorded Reference Dataset</option>
                  </select>
                </div>

                {source === 'simulator' && (
                  <div>
                    <label
                      htmlFor="live-scenario"
                      className="block text-xs font-medium text-slate-600"
                    >
                      Movement Scenario
                    </label>
                    <select
                      id="live-scenario"
                      value={scenario}
                      disabled={liveState === 'running' || liveState === 'paused'}
                      onChange={(e) => setScenario(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-800"
                    >
                      {SCENARIO_OPTIONS.map((sc) => (
                        <option key={sc.id} value={sc.id}>
                          {sc.label}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <div className="grid grid-cols-2 gap-2">
                  {!effectivePlan && (
                    <div>
                      <label htmlFor="live-reps" className="block text-xs font-medium text-slate-600">
                        Repetitions
                      </label>
                      <input
                        id="live-reps"
                        type="number"
                        min={2}
                        max={20}
                        value={repetitions}
                        disabled={liveState === 'running' || liveState === 'paused'}
                        onChange={(e) => setRepetitions(Number(e.target.value))}
                        className="mt-1 w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-800"
                      />
                    </div>
                  )}
                  <div className={!effectivePlan ? '' : 'col-span-2'}>
                    <label
                      htmlFor="live-speed"
                      className="block text-xs font-medium text-slate-600"
                    >
                      Stream Pacing
                    </label>
                    <select
                      id="live-speed"
                      value={speedMultiplier}
                      disabled={liveState === 'running' || liveState === 'paused'}
                      onChange={(e) => setSpeedMultiplier(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800"
                    >
                      <option value={1}>1x Real-Time</option>
                      <option value={2}>2x Fast Demo</option>
                      <option value={8}>8x Accelerated Demo</option>
                    </select>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2 pt-2">
                  {(liveState === 'idle' || liveState === 'error' || liveState === 'completed') && (
                    <button
                      type="button"
                      onClick={() => void startSession()}
                      disabled={!selectedPatient}
                      className="flex-1 rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                    >
                      Start Session
                    </button>
                  )}

                  {liveState === 'running' && (
                    <button
                      type="button"
                      onClick={() => sendControl('pause')}
                      className="flex-1 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                    >
                      Pause
                    </button>
                  )}

                  {liveState === 'paused' && (
                    <button
                      type="button"
                      onClick={() => sendControl('resume')}
                      className="flex-1 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                    >
                      Resume
                    </button>
                  )}

                  {(liveState === 'running' || liveState === 'paused') && (
                    <button
                      type="button"
                      onClick={() => sendControl('stop')}
                      className="flex-1 rounded-lg border border-rose-300 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                    >
                      Stop &amp; Finish
                    </button>
                  )}
                </div>

                {liveState !== 'idle' && (
                  <div className="space-y-1 pt-1">
                    <div className="flex justify-between text-[11px] text-slate-500">
                      <span>Stream progress</span>
                      <span>{Math.round(progress * 100)}%</span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-brand-600 transition-all"
                        style={{ width: `${Math.round(progress * 100)}%` }}
                      />
                    </div>
                  </div>
                )}
              </div>
            </section>
          </div>

          {/* Live Kinematic Metrics */}
          <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
            <div className="rounded-xl border border-slate-200 bg-white p-3.5">
              <div className="text-[11px] text-slate-500">Knee Angle</div>
              <div className="mt-1 text-2xl font-bold tabular-nums text-brand-700">
                {telemetry ? `${telemetry.knee_angle_deg.toFixed(1)}°` : '—'}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3.5">
              <div className="text-[11px] text-slate-500">Movement Phase</div>
              <div className="mt-1 text-lg font-semibold capitalize text-slate-900">
                {telemetry?.phase ?? 'idle'}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3.5">
              <div className="text-[11px] text-slate-500">Repetitions</div>
              <div className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
                {telemetry ? `${telemetry.repetition_count} / ${targetReps}` : `0 / ${targetReps}`}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3.5">
              <div className="text-[11px] text-slate-500">Rep Duration</div>
              <div className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
                {telemetry ? `${telemetry.current_rep_duration_s.toFixed(1)}s` : '—'}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3.5">
              <div className="text-[11px] text-slate-500">Measured ROM</div>
              <div className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
                {telemetry ? `${telemetry.measured_rom_deg.toFixed(1)}°` : '—'}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3.5">
              <div className="text-[11px] text-slate-500">Speed</div>
              <div className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
                {telemetry ? `${telemetry.movement_speed_dps.toFixed(0)}°/s` : '—'}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3.5">
              <div className="text-[11px] text-slate-500">Consistency</div>
              <div className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
                {telemetry ? `${telemetry.consistency_score.toFixed(0)}%` : '—'}
              </div>
            </div>
          </section>

          {/* Calibration & Data Quality Status Bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600">
            <div className="flex flex-wrap items-center gap-4">
              <span>
                Calibration:{' '}
                <strong
                  className={
                    telemetry?.calibration.is_calibrated ? 'text-emerald-700' : 'text-amber-700'
                  }
                >
                  {telemetry?.calibration.is_calibrated
                    ? 'Calibrated (Thigh & Shin static bias zeroed)'
                    : telemetry?.calibration.thigh_status ?? 'Waiting for stream'}
                </strong>
              </span>
              <span>
                Data Quality:{' '}
                <strong className="capitalize text-slate-900">
                  {telemetry?.data_quality.status ?? 'ready'}
                </strong>
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-4 font-mono text-[11px]">
              <span>Rate: {telemetry?.data_quality.sampling_rate_hz ?? 0} Hz</span>
              <span>Dropped: {telemetry?.data_quality.dropped_pct ?? 0}%</span>
              <span>Samples: {telemetry?.data_quality.sample_count ?? 0}</span>
            </div>
          </div>

          {/* Live Charts + Feedback Feed */}
          <div className="grid gap-6 lg:grid-cols-3">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs lg:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">
                    Real-Time Knee Flexion / Extension Angle
                  </h2>
                  <p className="text-xs text-slate-500">
                    Continuous sagittal knee angle (°) vs configured target flexion (
                    {effectivePlan?.target_max_flexion_deg ?? 90}°)
                  </p>
                </div>
              </div>

              <div className="mt-4 h-64 w-full">
                {chartData.length === 0 ? (
                  <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-slate-200 text-xs text-slate-400">
                    Press Start Session to stream live processed IMU kinematics
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="time_s" tickFormatter={(v) => `${v}s`} fontSize={11} />
                      <YAxis domain={[0, 130]} unit="°" fontSize={11} />
                      <Tooltip />
                      <ReferenceLine
                        y={effectivePlan?.target_max_flexion_deg ?? 90}
                        stroke="#0f766e"
                        strokeDasharray="4 4"
                      />
                      <Line
                        type="monotone"
                        dataKey="knee_angle_deg"
                        name="Knee Angle (°)"
                        stroke="#1764e8"
                        strokeWidth={2.5}
                        dot={false}
                        isAnimationActive={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                )}
              </div>
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
              <h2 className="text-sm font-semibold text-slate-900">Movement Guidance</h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Real-time phase, tempo, and sensor quality cues (non-diagnostic)
              </p>

              <div className="mt-3 max-h-64 space-y-2 overflow-y-auto pr-1">
                {feedbackFeed.length === 0 ? (
                  <p className="text-xs text-slate-400">
                    Guidance cues will appear here once movement begins.
                  </p>
                ) : (
                  feedbackFeed.map((ev, idx) => (
                    <div
                      key={`${ev.code}-${ev.timestamp_s}-${idx}`}
                      className={`rounded-xl border px-3 py-2 text-xs ${FEEDBACK_STYLE[ev.severity]}`}
                    >
                      <div className="flex items-center justify-between gap-2 font-semibold">
                        <span>{ev.message}</span>
                        <span className="font-mono text-[10px] opacity-75">
                          {ev.timestamp_s.toFixed(1)}s
                        </span>
                      </div>
                      {ev.detail && <p className="mt-0.5 text-[11px] opacity-90">{ev.detail}</p>}
                    </div>
                  ))
                )}
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  )
}
