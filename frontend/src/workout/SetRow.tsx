import { useState } from 'react'
import type { ExerciseBrief } from '../api/client'
import { Button, ListRow, PrimaryButton } from '../ui/kit'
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
  'h-12 w-11 shrink-0 border-2 border-fg text-secondary active:bg-fg active:text-bg'
const numberInput =
  'h-12 w-0 min-w-0 flex-1 border-2 border-transparent text-center text-secondary text-signal caret-signal placeholder:text-fg/70 placeholder:uppercase focus:border-signal'

export function Stepper(props: {
  label: string
  value: number | null
  onChange: (value: number | null) => void
  onStep: (direction: 1 | -1) => void
  decimal?: boolean
  placeholder?: string
}) {
  return (
    <div className="flex flex-1 basis-36 items-center gap-1">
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
        <ListRow
          status={logged ? 'done' : 'pending'}
          onClick={() => {
            if (logged) {
              setDraft({ weight: logged.weight, reps: logged.reps, seconds: logged.seconds })
              setEditing(true)
            } else props.onFocus()
          }}
          value={logged?.rir != null && `RIR ${logged.rir === 4 ? '4+' : logged.rir}`}
        >
          <span className="mr-3">{props.setNumber}</span>
          {props.loggedAs && <span className="mr-2">{props.loggedAs.name}</span>}
          {describeSet(logged ?? props.draft, props.loggedAs ?? exercise)}
          {weighted &&
            exercise.tracking === 'weight_reps' &&
            (logged ?? props.draft).weight != null &&
            ` ${props.units}`}
        </ListRow>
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
    <div className="flex flex-col gap-2 py-1">
      <ListRow
        status="current"
        value={
          <>
            {weighted && (exercise.loadable ? `added ${props.units}` : props.units)}
            {weighted && ' · '}
            {timed ? 'seconds' : 'reps'}
          </>
        }
      >
        Set {props.setNumber}
      </ListRow>
      <div className="flex flex-wrap items-center gap-2">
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
      <PrimaryButton stripe={false} disabled={!canConfirm} onClick={confirm}>
        {editing ? 'Save' : 'Done'}
      </PrimaryButton>
      {editing && (
        <div className="flex gap-2">
          <Button
            onClick={() => {
              setEditing(false)
              props.onDelete()
            }}
          >
            Delete
          </Button>
          <Button onClick={() => setEditing(false)}>Cancel</Button>
        </div>
      )}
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
    <div className="flex flex-col gap-2 py-2" role="group" aria-label="Reps in reserve">
      <span>Reps in reserve</span>
      <div className="grid grid-cols-3 gap-1 min-[360px]:grid-cols-6">
        {RIR_CHOICES.map((rir) => (
          <button
            key={rir}
            type="button"
            onClick={() => onPick(rir)}
            className={`h-12 border-2 text-secondary ${
              rir === target ? 'border-signal text-signal' : 'border-fg'
            }`}
          >
            {rir === 4 ? '4+' : rir}
          </button>
        ))}
        <button type="button" onClick={() => onPick(null)} className="h-12 border-2 border-fg">
          Skip
        </button>
      </div>
    </div>
  )
}
