import type {
  AnomalyEvent,
  Patient,
  PatientBaseline,
  Physiotherapist,
  PredictionResult,
  RehabilitationSession,
  SymptomReport,
} from '../../lib/api'
import { formatDateTime, formatDeg, type ParsedSessionMetrics } from '../../lib/metrics'

interface ProgressReportPanelProps {
  patient: Patient
  physiotherapist: Physiotherapist | null
  sessions: RehabilitationSession[]
  metricsBySessionId: Record<string, ParsedSessionMetrics>
  symptomsBySessionId: Record<string, SymptomReport[]>
  baseline: PatientBaseline | null
  anomalies: AnomalyEvent[]
  predictions: PredictionResult[]
}

export function ProgressReportPanel({
  patient,
  physiotherapist,
  sessions,
  metricsBySessionId,
  symptomsBySessionId,
  baseline,
  anomalies,
  predictions,
}: ProgressReportPanelProps) {
  const chronological = [...sessions]
    .filter((s) => metricsBySessionId[s.id]?.isProcessed)
    .sort((a, b) => new Date(a.started_at).getTime() - new Date(b.started_at).getTime())

  const earliest = chronological[0]
  const latest = chronological[chronological.length - 1]
  const earliestRom = earliest ? metricsBySessionId[earliest.id]?.summary['overall_rom_deg'] : undefined
  const latestRom = latest ? metricsBySessionId[latest.id]?.summary['overall_rom_deg'] : undefined
  const romChange =
    earliestRom !== undefined && latestRom !== undefined ? latestRom - earliestRom : undefined

  const allSymptoms = Object.values(symptomsBySessionId).flat()
  const avgPain =
    allSymptoms.length > 0
      ? allSymptoms.reduce((acc, s) => acc + s.pain_score, 0) / allSymptoms.length
      : null

  const latestRomPred = predictions.find(
    (p) => p.predicted_metric === 'next_session_overall_rom_deg',
  )

  const exportJson = () => {
    const payload = {
      generated_at: new Date().toISOString(),
      patient,
      physiotherapist,
      baseline,
      processed_sessions_count: chronological.length,
      earliest_rom_deg: earliestRom ?? null,
      latest_rom_deg: latestRom ?? null,
      rom_change_deg: romChange ?? null,
      anomalies_summary: {
        total: anomalies.length,
        unreviewed: anomalies.filter((a) => a.review_status === 'unreviewed').length,
        confirmed: anomalies.filter((a) => a.review_status === 'confirmed').length,
      },
      latest_experimental_prediction: latestRomPred ?? null,
      disclaimer:
        'Engineering / simulated rehabilitation summary. Experimental ML outputs are not clinically validated.',
    }
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `kneepulse-progress-${patient.patient_code}.json`
    link.click()
    URL.revokeObjectURL(url)
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4">
        <div>
          <h2 className="text-lg font-bold text-slate-900">
            Rehabilitation Progress Report
          </h2>
          <p className="text-xs text-slate-500">
            Patient: {patient.display_name} ({patient.patient_code}) · Clinician:{' '}
            {physiotherapist?.display_name ?? 'Assigned Physiotherapist'}
          </p>
        </div>
        <div className="no-print flex gap-2">
          <button
            type="button"
            onClick={exportJson}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            Export Report JSON
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
          >
            Print Progress Report
          </button>
        </div>
      </div>

      <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl bg-slate-50 p-3.5">
          <div className="text-xs text-slate-500">Earliest → Latest ROM</div>
          <div className="mt-1 text-base font-bold text-slate-900">
            {formatDeg(earliestRom)} → {formatDeg(latestRom)}
          </div>
          {romChange !== undefined && (
            <div className="text-xs text-slate-600">
              Net change: {romChange >= 0 ? '+' : ''}
              {romChange.toFixed(1)}°
            </div>
          )}
        </div>
        <div className="rounded-xl bg-slate-50 p-3.5">
          <div className="text-xs text-slate-500">Personalised Baseline</div>
          <div className="mt-1 text-base font-bold text-slate-900">
            {formatDeg(baseline?.features['overall_rom_deg']?.median)}
          </div>
          <div className="text-xs text-slate-600">
            {baseline?.is_established ? 'Established' : 'Learning'} ({baseline?.session_count ?? 0}{' '}
            sessions)
          </div>
        </div>
        <div className="rounded-xl bg-slate-50 p-3.5">
          <div className="text-xs text-slate-500">Adherence &amp; Symptoms</div>
          <div className="mt-1 text-base font-bold text-slate-900">
            {chronological.length} / {sessions.length} processed
          </div>
          <div className="text-xs text-slate-600">
            {avgPain !== null ? `Mean pain ${avgPain.toFixed(1)}/10 (${allSymptoms.length} logs)` : 'No symptom logs'}
          </div>
        </div>
        <div className="rounded-xl bg-slate-50 p-3.5">
          <div className="text-xs text-slate-500">Anomaly Review Status</div>
          <div className="mt-1 text-base font-bold text-slate-900">{anomalies.length} total</div>
          <div className="text-xs text-slate-600">
            {anomalies.filter((a) => a.review_status === 'confirmed').length} confirmed ·{' '}
            {anomalies.filter((a) => a.review_status === 'unreviewed').length} unreviewed
          </div>
        </div>
      </div>

      {latestRomPred && (
        <div className="mt-5 rounded-xl border border-violet-200 bg-violet-50/40 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold text-violet-900 uppercase">
              Experimental Forecast ({latestRomPred.model_version})
            </span>
            <span className="text-xs text-slate-500">
              Generated {formatDateTime(latestRomPred.generated_at)}
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-800">
            Next-session ROM estimate: <strong>{latestRomPred.predicted_value.toFixed(1)}°</strong>{' '}
            (90% CI {latestRomPred.confidence_interval_low?.toFixed(1)}–
            {latestRomPred.confidence_interval_high?.toFixed(1)}°) —{' '}
            <em>experimental, not clinically validated.</em>
          </p>
        </div>
      )}

      <p className="mt-5 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
        Disclaimer: This summary reflects software-processed dual-IMU measurements (currently
        simulated/research data) and experimental ML outputs. It does not replace clinical assessment.
      </p>
    </section>
  )
}
