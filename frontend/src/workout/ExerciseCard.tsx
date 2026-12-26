import { useState } from 'react'
import type { ExerciseBrief, ItemPlan } from '../api/client'
import { newId } from '../lib/id'
import { getRestSeconds } from '../lib/settings'
import { Button } from '../ui/kit'
import SetRow from './SetRow'
import {
  addSet,
  confirmSet,
  describeSet,
  exerciseFor,
  isSwapped,
  lastFor,
  prefill,
  removeSet,
  rowCount,
  setRir,
  setsFor,
  targetFor,
  type ActiveSession,
} from './state'
import { apply, update } from './store'

/** Every exercise a set in this slot may have been logged with. */
function knownExercises(session: ActiveSession, item: ItemPlan): Map<string, ExerciseBrief> {
  const all = [
    item.exercise,
    ...item.alternatives,
    ...(item.ladder?.stages.map((s) => s.exercise) ?? []),
  ]
  const swapped = session.swaps[item.item_id]
  if (swapped) all.push(swapped)
  return new Map(all.map((e) => [e.id, e]))
}

function prescription(item: ItemPlan, sets: number, timed: boolean): string {
  const amount = timed
    ? `${item.seconds} s`
    : item.rep_min === item.rep_max
      ? `${item.rep_min}`
      : `${item.rep_min}–${item.rep_max}`
  return `${sets} × ${amount}${item.per_side ? ' per side' : ''} · RIR ${item.target_rir}`
}

export default function ExerciseCard({
  session,
  item,
  onSwap,
}: {
  session: ActiveSession
  item: ItemPlan
  onSwap: () => void
}) {
  const exercise = exerciseFor(session, item)
  const target = targetFor(session, item)
  const last = lastFor(session, item)
  const logged = setsFor(session, item.item_id)
  const rows = rowCount(session, item)
  const units = session.plan.program.units
  const timed = exercise.tracking === 'time'
  const firstOpen = Array.from({ length: rows }, (_, i) => i + 1).find(
    (n) => !logged.some((s) => s.setNumber === n),
  )
  const [focused, setFocused] = useState<number | null>(null)
  const current =
    focused !== null && !logged.some((s) => s.setNumber === focused) ? focused : firstOpen
  const [showReason, setShowReason] = useState(false)
  const done = firstOpen === undefined
  const stage = item.ladder?.stages.find((s) => s.stage === item.ladder?.current_stage)
  const known = knownExercises(session, item)

  return (
    <section className="flex flex-col gap-2 border-2 border-fg p-3">
      <header className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-secondary">
            {done && <span aria-hidden>[X] </span>}
            {exercise.name}
          </h2>
          <p>
            {prescription(item, target?.sets ?? item.sets, timed)}
            {item.sets < item.planned_sets &&
              (session.plan.program.is_deload ? ' · deload' : ' · reduced')}
          </p>
          {isSwapped(session, item) && (
            <p className="text-signal">Swapped from {item.exercise.name}</p>
          )}
          {item.ladder && stage && !isSwapped(session, item) && (
            <p>
              {item.ladder.name}: stage {stage.stage} of {item.ladder.stages.length}
            </p>
          )}
        </div>
        <Button fit onClick={onSwap}>
          Swap
        </Button>
      </header>

      {target && (
        <button
          type="button"
          onClick={() => setShowReason(!showReason)}
          className="min-h-11 text-left"
        >
          <span className="text-signal">
            Target {target.sets} × {describeSet(target, exercise)}
            {target.weight != null && exercise.tracking === 'weight_reps' && ` ${units}`}
          </span>
          {target.reason && (
            <span className={`block ${showReason ? '' : 'truncate'}`}>{target.reason}</span>
          )}
        </button>
      )}
      {!target && !last && exercise.tracking === 'weight_reps' && (
        <p>First time: the weight you enter becomes the baseline.</p>
      )}
      {last && (
        <p>
          Last{' '}
          {new Date(last.date + 'T12:00:00').toLocaleDateString(undefined, {
            day: 'numeric',
            month: 'short',
          })}
          : <span>{last.sets.map((s) => describeSet(s, exercise)).join(' · ')}</span>
        </p>
      )}
      {item.note && <p>Note: {item.note}</p>}

      <div className="mt-1 flex flex-col gap-1">
        {Array.from({ length: rows }, (_, i) => i + 1).map((n) => {
          const set = logged.find((s) => s.setNumber === n)
          const earlier = logged.filter((s) => s.setNumber < n)
          const loggedAs =
            set && set.exerciseId !== exercise.id ? known.get(set.exerciseId) : undefined
          return (
            <SetRow
              key={`${n}-${exercise.id}`}
              setNumber={n}
              exercise={exercise}
              units={units}
              logged={set}
              loggedAs={loggedAs}
              draft={prefill(item, exercise, target, last, earlier, n)}
              current={n === current}
              askRir={set !== undefined && session.askRirFor === set.id}
              targetRir={item.target_rir}
              onFocus={() => setFocused(n)}
              onConfirm={(draft) => {
                setFocused(null)
                void apply((s) =>
                  confirmSet(s, item, n, draft, newId(), new Date(), getRestSeconds()),
                )
              }}
              onRir={(rir) => set && void apply((s) => setRir(s, set.id, rir))}
              onDelete={() => set && void apply((s) => removeSet(s, set.id))}
            />
          )
        })}
      </div>
      <Button onClick={() => void update((s) => addSet(s, item.item_id))}>+ Add set</Button>
    </section>
  )
}
