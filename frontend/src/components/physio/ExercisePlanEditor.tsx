import { useState, type FormEvent } from 'react'
import type { ExercisePlan, ExercisePlanCreate, ExercisePlanUpdate } from '../../lib/api'

interface ExercisePlanEditorProps {
  patientId: string
  physiotherapistId: string | null
  plans: ExercisePlan[]
  busyAction: string | null
  onCreatePlan: (payload: ExercisePlanCreate) => Promise<void>
  onUpdatePlan: (planId: string, payload: ExercisePlanUpdate) => Promise<void>
}

export function ExercisePlanEditor({
  patientId,
  physiotherapistId,
  plans,
  busyAction,
  onCreatePlan,
  onUpdatePlan,
}: ExercisePlanEditorProps) {
  const existing = plans[0] ?? null
  const [editingPlanId, setEditingPlanId] = useState<string | 'new'>(existing ? existing.id : 'new')
  const [title, setTitle] = useState(
    existing?.title ?? 'Seated Knee Flexion & Extension — Target Program',
  )
  const [limb, setLimb] = useState<'left' | 'right'>(existing?.affected_limb ?? 'right')
  const [instructions, setInstructions] = useState(
    existing?.instructions ??
      'Sit comfortably with thigh supported cleanly. Slowly extend your knee toward full extension, hold briefly without locking, then smoothly return to seated flexion.',
  )
  const [targetReps, setTargetReps] = useState(existing?.target_repetitions ?? 8)
  const [targetRom, setTargetRom] = useState(existing?.target_rom_deg ?? 75)
  const [targetFlexion, setTargetFlexion] = useState(existing?.target_max_flexion_deg ?? 90)
  const [targetExtension, setTargetExtension] = useState(existing?.target_min_extension_deg ?? 15)
  const [targetDuration, setTargetDuration] = useState(existing?.target_rep_duration_s ?? 3.5)
  const [weeklyGoal, setWeeklyGoal] = useState(existing?.target_sessions_per_week ?? 5)
  const [notes, setNotes] = useState(existing?.clinician_notes ?? '')
  const [status, setStatus] = useState<ExercisePlan['status']>(existing?.status ?? 'active')

  function selectPlan(planId: string | 'new') {
    setEditingPlanId(planId)
    if (planId === 'new') {
      setTitle('Seated Knee Flexion & Extension — New Phase')
      setLimb('right')
      setTargetReps(8)
      setTargetRom(75)
      setTargetFlexion(90)
      setTargetExtension(15)
      setTargetDuration(3.5)
      setWeeklyGoal(5)
      setNotes('')
      setStatus('active')
      return
    }
    const found = plans.find((p) => p.id === planId)
    if (!found) return
    setTitle(found.title)
    setLimb(found.affected_limb)
    setInstructions(found.instructions)
    setTargetReps(found.target_repetitions)
    setTargetRom(found.target_rom_deg)
    setTargetFlexion(found.target_max_flexion_deg)
    setTargetExtension(found.target_min_extension_deg)
    setTargetDuration(found.target_rep_duration_s)
    setWeeklyGoal(found.target_sessions_per_week)
    setNotes(found.clinician_notes ?? '')
    setStatus(found.status)
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (editingPlanId === 'new') {
      await onCreatePlan({
        patient_id: patientId,
        physiotherapist_id: physiotherapistId,
        title,
        exercise_type: 'seated_knee_flexion_extension',
        affected_limb: limb,
        instructions,
        target_repetitions: targetReps,
        target_rom_deg: targetRom,
        target_max_flexion_deg: targetFlexion,
        target_min_extension_deg: targetExtension,
        target_rep_duration_s: targetDuration,
        target_sessions_per_week: weeklyGoal,
        clinician_notes: notes || null,
        status,
      })
    } else {
      await onUpdatePlan(editingPlanId, {
        title,
        affected_limb: limb,
        instructions,
        target_repetitions: targetReps,
        target_rom_deg: targetRom,
        target_max_flexion_deg: targetFlexion,
        target_min_extension_deg: targetExtension,
        target_rep_duration_s: targetDuration,
        target_sessions_per_week: weeklyGoal,
        clinician_notes: notes || null,
        status,
      })
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900">Patient Exercise Plans</h2>
          <button
            type="button"
            onClick={() => selectPlan('new')}
            className="rounded-lg bg-teal-700 px-2.5 py-1 text-xs font-semibold text-white hover:bg-teal-800"
          >
            + New Plan
          </button>
        </div>

        <p className="mt-1 text-[11px] text-slate-500">
          Clinician-entered movement targets used by patient guidance &amp; scoring.
        </p>

        <div className="mt-3 space-y-2">
          {plans.length === 0 ? (
            <p className="rounded-xl border border-dashed border-slate-200 p-4 text-xs text-slate-500">
              No exercise plans configured for this patient yet. Use the form to assign one.
            </p>
          ) : (
            plans.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => selectPlan(p.id)}
                className={`w-full rounded-xl border p-3 text-left text-xs transition ${
                  editingPlanId === p.id
                    ? 'border-teal-500 bg-teal-50/60'
                    : 'border-slate-200 hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center justify-between gap-2 font-semibold text-slate-900">
                  <span>{p.title}</span>
                  <span className="rounded-full bg-white px-2 py-0.5 text-[10px] uppercase text-slate-600">
                    {p.status}
                  </span>
                </div>
                <div className="mt-1 text-[11px] text-slate-600">
                  {p.target_repetitions} reps · {p.target_rom_deg}° ROM · {p.affected_limb} knee
                </div>
              </button>
            ))
          )}
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs lg:col-span-2">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              {editingPlanId === 'new' ? 'Assign New Exercise Plan' : 'Edit Exercise Plan & Targets'}
            </h2>
            <p className="text-xs text-slate-500">
              Changes immediately update the patient’s assigned targets and scoring thresholds.
            </p>
          </div>
          <span className="rounded-full bg-teal-100 px-2.5 py-0.5 text-[11px] font-semibold text-teal-800">
            Clinician-Entered Configuration
          </span>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="sm:col-span-2">
              <label htmlFor="plan-title" className="block text-xs font-medium text-slate-700">
                Plan Title
              </label>
              <input
                id="plan-title"
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="plan-limb" className="block text-xs font-medium text-slate-700">
                Target Limb
              </label>
              <select
                id="plan-limb"
                value={limb}
                onChange={(e) => setLimb(e.target.value as 'left' | 'right')}
                className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
              >
                <option value="right">Right</option>
                <option value="left">Left</option>
              </select>
            </div>
          </div>

          <div>
            <label htmlFor="plan-instructions" className="block text-xs font-medium text-slate-700">
              Patient Exercise Instructions
            </label>
            <textarea
              id="plan-instructions"
              rows={3}
              required
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label htmlFor="plan-rom" className="block text-xs font-medium text-slate-700">
                Target ROM (°)
              </label>
              <input
                id="plan-rom"
                type="number"
                step="0.5"
                min={10}
                max={150}
                value={targetRom}
                onChange={(e) => setTargetRom(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="plan-reps" className="block text-xs font-medium text-slate-700">
                Target Repetitions
              </label>
              <input
                id="plan-reps"
                type="number"
                min={1}
                max={200}
                value={targetReps}
                onChange={(e) => setTargetReps(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="plan-duration" className="block text-xs font-medium text-slate-700">
                Target Rep Duration (s)
              </label>
              <input
                id="plan-duration"
                type="number"
                step="0.5"
                min={0.5}
                max={30}
                value={targetDuration}
                onChange={(e) => setTargetDuration(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="plan-flexion" className="block text-xs font-medium text-slate-700">
                Target Flexion (°)
              </label>
              <input
                id="plan-flexion"
                type="number"
                step="1"
                min={10}
                max={150}
                value={targetFlexion}
                onChange={(e) => setTargetFlexion(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="plan-extension" className="block text-xs font-medium text-slate-700">
                Target Extension (°)
              </label>
              <input
                id="plan-extension"
                type="number"
                step="1"
                min={0}
                max={90}
                value={targetExtension}
                onChange={(e) => setTargetExtension(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="plan-status" className="block text-xs font-medium text-slate-700">
                Plan Status
              </label>
              <select
                id="plan-status"
                value={status}
                onChange={(e) => setStatus(e.target.value as ExercisePlan['status'])}
                className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
              >
                <option value="active">Active</option>
                <option value="paused">Paused</option>
                <option value="completed">Completed</option>
                <option value="archived">Archived</option>
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="plan-weekly" className="block text-xs font-medium text-slate-700">
                Sessions / Week
              </label>
              <input
                id="plan-weekly"
                type="number"
                min={1}
                max={21}
                value={weeklyGoal}
                onChange={(e) => setWeeklyGoal(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
              />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="plan-notes" className="block text-xs font-medium text-slate-700">
                Clinician Notes (Clinician-Entered)
              </label>
              <input
                id="plan-notes"
                type="text"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Optional rehabilitation progression notes"
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
              />
            </div>
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={busyAction === 'save-plan'}
              className="rounded-lg bg-teal-700 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
            >
              {busyAction === 'save-plan'
                ? 'Saving Plan…'
                : editingPlanId === 'new'
                  ? 'Assign Exercise Plan'
                  : 'Save Exercise Plan Targets'}
            </button>
          </div>
        </form>
      </section>
    </div>
  )
}
