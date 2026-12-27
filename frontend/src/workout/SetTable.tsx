import { useState } from 'react'
import type { ExerciseBrief } from '../api/client'
import { Button, PrimaryButton } from '../ui/kit'
import Stepper from '../ui/Stepper'
import {
  RIR_CHOICES,
  describeSet,
  formatNumber,
  stepCount,
  stepWeight,
  type Draft,
  type LocalSet,
} from './state'

export type SetView = {
  number: number
  logged?: LocalSet
  /** Set when a logged set was done with another exercise (before a swap). */
  loggedAs?: ExerciseBrief
  /** Pre-filled values for a set that is still to do. */
  draft: Draft
}

const isWeighted = (e: ExerciseBrief) => e.tracking === 'weight_reps' || e.loadable
const rirText = (rir: number) => (rir === 4 ? '4+' : String(rir))

/**
 * The sets of one exercise as a table. Only the set being worked on is filled with the signal
 * colour; its steppers, or the question about the set just logged, are below the table.
 */
export default function SetTable({
  exercise,
  units,
  sets,
  current,
  askRirFor,
  targetRir,
  onConfirm,
  onRir,
  onDelete,
  onFocus,
}: {
  exercise: ExerciseBrief
  units: string
  sets: SetView[]
  /** Number of the next set to do. */
  current: number | undefined
  askRirFor: string | null
  targetRir: number
  onConfirm: (setNumber: number, draft: Draft) => void
  onRir: (setId: string, rir: number | null) => void
  onDelete: (setId: string) => void
  onFocus: (setNumber: number) => void
}) {
  /** The logged set being corrected. */
  const [editing, setEditing] = useState<string | null>(null)
  const edited = sets.find((s) => s.logged && s.logged.id === editing)
  const asked = edited ? undefined : sets.find((s) => s.logged && s.logged.id === askRirFor)
  const open = edited ?? (asked ? undefined : sets.find((s) => !s.logged && s.number === current))

  const weighted = isWeighted(exercise)
  const timed = exercise.tracking === 'time'
  const columns = weighted
    ? 'grid-cols-[2.25rem_1.3fr_1fr_5.5rem]'
    : 'grid-cols-[2.25rem_1fr_5.5rem]'

  const values = (set: SetView) => {
    const { weight, reps, seconds } = set.logged ?? set.draft
    const amount = timed ? seconds : reps
    return (
      <>
        {weighted && (
          <span>
            {exercise.loadable && weight ? '+' : ''}
            {exercise.loadable && !weight ? 'None' : formatNumber(weight)}
          </span>
        )}
        <span>{amount ?? '–'}</span>
      </>
    )
  }

  const editor = open && {
    draft: open.logged
      ? { weight: open.logged.weight, reps: open.logged.reps, seconds: open.logged.seconds }
      : open.draft,
    exercise: open.loggedAs ?? exercise,
  }

  return (
    <div className="flex flex-col gap-3">
      <div>
        <div aria-hidden className={`grid ${columns} px-2.5 pb-1 text-label text-soft`}>
          <span>Set</span>
          {weighted && <span>{exercise.loadable ? 'Added' : 'Weight'}</span>}
          <span>{timed ? 'Seconds' : 'Reps'}</span>
          <span className="text-right">In reserve</span>
        </div>
        <ul>
          {sets.map((set) => {
            const { logged, loggedAs } = set
            const now = set === open
            const state = now
              ? logged
                ? 'Editing'
                : 'Now'
              : !logged
                ? 'To do'
                : logged.rir === null
                  ? 'Done'
                  : rirText(logged.rir)
            const tone = now
              ? 'bg-signal font-semibold text-on-signal'
              : logged
                ? 'bg-done'
                : 'text-soft'
            const spoken = [
              `Set ${set.number}`,
              loggedAs?.name,
              describeSet(logged ?? set.draft, loggedAs ?? exercise),
              logged && !now ? 'done' : state.toLowerCase(),
              logged?.rir != null && `${rirText(logged.rir)} in reserve`,
            ]
            return (
              <li key={set.number} className="border-t border-line">
                <button
                  type="button"
                  aria-label={spoken.filter(Boolean).join(', ')}
                  aria-current={now ? 'step' : undefined}
                  onClick={() => {
                    if (logged) setEditing(logged.id)
                    else {
                      setEditing(null)
                      onFocus(set.number)
                    }
                  }}
                  className={`grid min-h-12 w-full items-center px-2.5 py-1 text-left text-heading ${columns} ${tone}`}
                >
                  <span>{set.number}</span>
                  {loggedAs ? (
                    <span className={`${weighted ? 'col-span-2' : ''} text-body break-words`}>
                      {loggedAs.name} {describeSet(logged!, loggedAs)}
                    </span>
                  ) : (
                    values(set)
                  )}
                  <span className="text-right">{state}</span>
                </button>
              </li>
            )
          })}
        </ul>
      </div>

      {open && editor && (
        <SetEditor
          // A changed pre-fill (for example after the previous set) starts the editor again.
          key={[
            open.number,
            open.logged?.id,
            editor.draft.weight,
            editor.draft.reps,
            editor.draft.seconds,
          ].join('|')}
          number={open.number}
          exercise={editor.exercise}
          units={units}
          initial={editor.draft}
          onConfirm={(draft) => {
            setEditing(null)
            onConfirm(open.number, draft)
          }}
          onDelete={
            open.logged &&
            (() => {
              setEditing(null)
              onDelete(open.logged!.id)
            })
          }
          onCancel={() => setEditing(null)}
        />
      )}
      {asked && (
        <RirQuestion
          timed={timed}
          target={targetRir}
          onPick={(rir) => onRir(asked.logged!.id, rir)}
        />
      )}
    </div>
  )
}

function SetEditor({
  number,
  exercise,
  units,
  initial,
  onConfirm,
  onDelete,
  onCancel,
}: {
  number: number
  exercise: ExerciseBrief
  units: string
  initial: Draft
  onConfirm: (draft: Draft) => void
  /** Only for a set that is already logged. */
  onDelete?: () => void
  onCancel: () => void
}) {
  const [draft, setDraft] = useState(initial)
  const timed = exercise.tracking === 'time'
  const ready = timed
    ? draft.seconds != null
    : draft.reps != null && (exercise.tracking !== 'weight_reps' || draft.weight != null)

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-2">
        {isWeighted(exercise) && (
          <div className="flex-[1.4_1_10.5rem]">
            <Stepper
              label="weight"
              caption={`${exercise.loadable ? 'Added weight' : 'Weight'}, ${units}`}
              decimal
              value={draft.weight}
              onChange={(weight) => setDraft({ ...draft, weight })}
              onStep={(d) =>
                setDraft({ ...draft, weight: stepWeight(draft.weight, exercise.increment, d) })
              }
            />
          </div>
        )}
        <div className="flex-[1_1_7.5rem]">
          {timed ? (
            <Stepper
              label="seconds"
              caption
              value={draft.seconds}
              onChange={(seconds) => setDraft({ ...draft, seconds })}
              onStep={(d) => setDraft({ ...draft, seconds: stepCount(draft.seconds, 5, d) })}
            />
          ) : (
            <Stepper
              label="reps"
              caption
              value={draft.reps}
              onChange={(reps) =>
                setDraft({ ...draft, reps: reps == null ? null : Math.round(reps) })
              }
              onStep={(d) => setDraft({ ...draft, reps: stepCount(draft.reps, 1, d) })}
            />
          )}
        </div>
      </div>
      <PrimaryButton disabled={!ready} onClick={() => onConfirm(draft)}>
        {onDelete ? 'Save' : 'Log'} set {number}
      </PrimaryButton>
      {onDelete && (
        <div className="flex gap-2">
          <Button onClick={onDelete}>Delete</Button>
          <Button onClick={onCancel}>Cancel</Button>
        </div>
      )}
    </div>
  )
}

function RirQuestion({
  timed,
  target,
  onPick,
}: {
  timed: boolean
  target: number
  onPick: (rir: number | null) => void
}) {
  return (
    <div className="flex flex-col gap-2.5" role="group" aria-label="Reps in reserve">
      <p className="text-long">
        {timed
          ? 'Set logged. How much was left, as reps in reserve?'
          : 'Set logged. How many more reps could you have done?'}
      </p>
      <div className="grid grid-cols-3 gap-1.5 min-[360px]:grid-cols-6">
        {RIR_CHOICES.map((rir) => (
          <button
            key={rir}
            type="button"
            onClick={() => onPick(rir)}
            className={`min-h-12 bg-bg text-heading ${rir === target ? 'frame-signal text-signal' : 'frame'}`}
          >
            {rirText(rir)}
          </button>
        ))}
        <button type="button" onClick={() => onPick(null)} className="frame min-h-12 bg-bg">
          Skip
        </button>
      </div>
    </div>
  )
}
