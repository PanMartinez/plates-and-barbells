import { useState } from 'react'
import type { ExerciseBrief } from '../api/client'
import {
  RIR_CHOICES,
  describeSet,
  formatNumber,
  stepCount,
  stepWeight,
  type Draft,
  type LocalSet,
} from './state'

type Props = {
  setNumber: number
  exercise: ExerciseBrief
  units: string
  logged: LocalSet | undefined
  /** Set when a logged set was done with another exercise (before a swap). */
  loggedAs?: ExerciseBrief
  draft: Draft
  /** The next set to do: shown with steppers. Other open sets show a one-line preview. */
  current: boolean
  askRir: boolean
  targetRir: number
  onConfirm: (draft: Draft) => void
  onRir: (rir: number | null) => void
  onDelete: () => void
  onFocus: () => void
}

const stepButton =
  'h-12 w-11 shrink-0 rounded-lg bg-neutral-800 text-2xl leading-none active:bg-neutral-700'
const numberInput =
  'h-12 w-14 min-w-0 rounded-lg bg-transparent text-center text-2xl font-semibold tabular-nums outline-none focus:bg-neutral-800'

function Stepper(props: {
  label: string
  value: number | null
  onChange: (value: number | null) => void
  onStep: (direction: 1 | -1) => void
  decimal?: boolean
  placeholder?: string
}) {
  return (
    <div className="flex flex-1 items-center justify-between gap-1">
      <button
        type="button"
        aria-label={`Less ${props.label}`}
        className={stepButton}
        onClick={() => props.onStep(-1)}
      >
        −
      </button>
      <input
        aria-label={props.label}
        className={numberInput}
        inputMode={props.decimal ? 'decimal' : 'numeric'}
        value={props.value == null ? '' : formatNumber(props.value)}
        placeholder={props.placeholder ?? '–'}
        onFocus={(e) => e.target.select()}
        onChange={(e) => {
          const text = e.target.value.replace(',', '.')
          if (text === '') return props.onChange(null)
          const value = Number(text)
          if (Number.isFinite(value) && value >= 0) props.onChange(value)
        }}
      />
      <button
        type="button"
        aria-label={`More ${props.label}`}
        className={stepButton}
        onClick={() => props.onStep(1)}
      >
        +
      </button>
    </div>
  )
}

export default function SetRow(props: Props) {
  const { exercise, logged } = props
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState<Draft>(props.draft)
  const draftKey = `${props.draft.weight}|${props.draft.reps}|${props.draft.seconds}`
  const [seenKey, setSeenKey] = useState(draftKey)
  // Follow a changed pre-fill (for example after the previous set) until the user edits.
  if (!editing && !logged && seenKey !== draftKey) {
    setSeenKey(draftKey)
    setDraft(props.draft)
  }

  const weighted = exercise.tracking === 'weight_reps' || exercise.loadable
  const timed = exercise.tracking === 'time'
  const open = (props.current && !logged) || editing

  if (!open) {
    return (
      <div>
        <button
          type="button"
          onClick={() => {
            if (logged) {
              setDraft({ weight: logged.weight, reps: logged.reps, seconds: logged.seconds })
              setEditing(true)
            } else props.onFocus()
          }}
          className={`flex h-12 w-full items-center gap-3 rounded-lg px-3 text-left ${
            logged ? 'bg-emerald-950/60 text-emerald-100' : 'text-neutral-500'
          }`}
        >
          <span className="w-6 text-sm text-neutral-500">{props.setNumber}</span>
          <span className="flex-1 text-lg tabular-nums">
            {props.loggedAs && (
              <span className="mr-2 text-xs text-neutral-400">{props.loggedAs.name}</span>
            )}
            {describeSet(logged ?? props.draft, props.loggedAs ?? exercise)}
            {weighted &&
              exercise.tracking === 'weight_reps' &&
              (logged ?? props.draft).weight != null &&
              ` ${props.units}`}
          </span>
          {logged && (
            <span className="text-sm text-neutral-400">
              {logged.rir == null ? '' : `RIR ${logged.rir === 4 ? '4+' : logged.rir}`}
            </span>
          )}
          {logged && <span className="text-emerald-400">✓</span>}
        </button>
        {logged && props.askRir && <RirChips target={props.targetRir} onPick={props.onRir} />}
      </div>
    )
  }

  const confirm = () => {
    props.onConfirm(draft)
    setEditing(false)
  }
  const canConfirm = timed
    ? draft.seconds != null
    : draft.reps != null && (exercise.tracking !== 'weight_reps' || draft.weight != null)

  return (
    <div className="flex flex-col gap-2 rounded-xl bg-neutral-900 p-2 ring-1 ring-amber-500/40">
      <div className="flex items-center justify-between px-1 text-xs text-neutral-400">
        <span>Set {props.setNumber}</span>
        <span>
          {weighted && (exercise.loadable ? `added ${props.units}` : props.units)}
          {weighted && ' · '}
          {timed ? 'seconds' : 'reps'}
        </span>
      </div>
      <div className="flex items-center gap-2">
        {weighted && (
          <Stepper
            label="weight"
            decimal
            placeholder={props.units}
            value={draft.weight}
            onChange={(weight) => setDraft({ ...draft, weight })}
            onStep={(d) =>
              setDraft({ ...draft, weight: stepWeight(draft.weight, exercise.increment, d) })
            }
          />
        )}
        {timed ? (
          <Stepper
            label="seconds"
            value={draft.seconds}
            onChange={(seconds) => setDraft({ ...draft, seconds })}
            onStep={(d) => setDraft({ ...draft, seconds: stepCount(draft.seconds, 5, d) })}
          />
        ) : (
          <Stepper
            label="reps"
            value={draft.reps}
            onChange={(reps) =>
              setDraft({ ...draft, reps: reps == null ? null : Math.round(reps) })
            }
            onStep={(d) => setDraft({ ...draft, reps: stepCount(draft.reps, 1, d) })}
          />
        )}
      </div>
      <div className="flex gap-2">
        {editing && (
          <>
            <button
              type="button"
              onClick={() => {
                setEditing(false)
                props.onDelete()
              }}
              className="h-14 rounded-xl px-4 text-red-400"
            >
              Delete
            </button>
            <button
              type="button"
              onClick={() => setEditing(false)}
              className="h-14 rounded-xl px-4 text-neutral-400"
            >
              Cancel
            </button>
          </>
        )}
        <button
          type="button"
          disabled={!canConfirm}
          onClick={confirm}
          className="h-14 flex-1 rounded-xl bg-amber-500 text-xl font-semibold text-neutral-950 disabled:opacity-40"
        >
          {editing ? 'Save' : 'Done ✓'}
        </button>
      </div>
    </div>
  )
}

export function RirChips({
  target,
  onPick,
}: {
  target: number
  onPick: (rir: number | null) => void
}) {
  return (
    <div className="flex items-center gap-2 px-1 py-2" role="group" aria-label="Reps in reserve">
      <span className="text-xs text-neutral-400">RIR</span>
      {RIR_CHOICES.map((rir) => (
        <button
          key={rir}
          type="button"
          onClick={() => onPick(rir)}
          className={`h-12 flex-1 rounded-full text-lg font-semibold ${
            rir === target ? 'bg-neutral-700 ring-1 ring-amber-500/60' : 'bg-neutral-800'
          }`}
        >
          {rir === 4 ? '4+' : rir}
        </button>
      ))}
      <button
        type="button"
        onClick={() => onPick(null)}
        className="h-12 px-2 text-sm text-neutral-500"
      >
        Skip
      </button>
    </div>
  )
}
