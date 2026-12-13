import { useState, type FormEvent } from 'react'
import type { SymptomReport, SymptomReportCreate } from '../lib/api'
import { formatDateTime } from '../lib/metrics'

interface SymptomLogCardProps {
  sessionId: string
  reports: SymptomReport[]
  onSubmit: (sessionId: string, payload: SymptomReportCreate) => Promise<void>
  busyAction: string | null
}

export function SymptomLogCard({
  sessionId,
  reports,
  onSubmit,
  busyAction,
}: SymptomLogCardProps) {
  const [painScore, setPainScore] = useState(2)
  const [stiffnessScore, setStiffnessScore] = useState(2)
  const [swelling, setSwelling] = useState(false)
  const [notes, setNotes] = useState('')

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    await onSubmit(sessionId, {
      pain_score: painScore,
      stiffness_score: stiffnessScore,
      swelling_reported: swelling,
      notes: notes.trim() ? notes.trim() : null,
    })
    setNotes('')
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
      <h3 className="text-base font-semibold text-slate-900">Symptom Logging</h3>
      <p className="mt-0.5 text-xs text-slate-500">
        Self-reported comfort context for this session — not a medical diagnosis.
      </p>

      <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <div className="flex justify-between text-xs font-medium text-slate-700">
              <label htmlFor="pain-score-input">Pain score (0–10)</label>
              <span className="font-semibold text-rose-700">{painScore} / 10</span>
            </div>
            <input
              id="pain-score-input"
              type="range"
              min={0}
              max={10}
              value={painScore}
              onChange={(e) => setPainScore(Number(e.target.value))}
              className="mt-1.5 w-full accent-brand-600"
            />
          </div>

          <div>
            <div className="flex justify-between text-xs font-medium text-slate-700">
              <label htmlFor="stiffness-score-input">Stiffness score (0–10)</label>
              <span className="font-semibold text-amber-700">{stiffnessScore} / 10</span>
            </div>
            <input
              id="stiffness-score-input"
              type="range"
              min={0}
              max={10}
              value={stiffnessScore}
              onChange={(e) => setStiffnessScore(Number(e.target.value))}
              className="mt-1.5 w-full accent-brand-600"
            />
          </div>
        </div>

        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={swelling}
            onChange={(e) => setSwelling(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-brand-600"
          />
          Self-reported swelling around the knee
        </label>

        <div>
          <label htmlFor="symptom-notes-input" className="block text-xs font-medium text-slate-700">
            Notes (optional)
          </label>
          <textarea
            id="symptom-notes-input"
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="e.g. mild tightness on first two extensions"
            className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
          />
        </div>

        <button
          type="submit"
          disabled={busyAction !== null}
          className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
        >
          {busyAction === 'log-symptom' ? 'Saving…' : 'Log Symptoms'}
        </button>
      </form>

      <div className="mt-5 border-t border-slate-100 pt-4">
        <h4 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
          Logged Entries ({reports.length})
        </h4>
        {reports.length === 0 ? (
          <p className="mt-2 text-xs text-slate-400">No symptom reports logged for this session yet.</p>
        ) : (
          <ul className="mt-2 space-y-2">
            {reports.map((rep) => (
              <li
                key={rep.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2 text-xs"
              >
                <div className="flex flex-wrap items-center gap-3">
                  <span className="font-semibold text-slate-800">Pain {rep.pain_score}/10</span>
                  <span className="font-semibold text-slate-800">Stiffness {rep.stiffness_score}/10</span>
                  {rep.swelling_reported && (
                    <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                      Swelling noted
                    </span>
                  )}
                  {rep.notes && <span className="text-slate-600">“{rep.notes}”</span>}
                </div>
                <span className="text-slate-400">{formatDateTime(rep.submitted_at)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  )
}
