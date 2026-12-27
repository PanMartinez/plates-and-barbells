import { useState } from 'react'
import type { ExerciseBrief, ItemPlan } from '../api/client'
import { newId } from '../lib/id'
import { restText } from '../lib/text'
import { Button } from '../ui/kit'
import SetTable, { type SetView } from './SetTable'
import {
  addSet,
  confirmSet,
  describeSets,
  describeTarget,
  exerciseFor,
  firstOpenSet,
  isSwapped,
  lastFor,
  prefill,
  removeSet,
  restSeconds,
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
      : `${item.rep_min} to ${item.rep_max}`
  const side = item.per_side ? ' per side' : ''
  return `${sets} ${sets === 1 ? 'set' : 'sets'} of ${amount}${side}, ${item.target_rir} in reserve`
}

/** An exercise that is not being worked on: one line that opens it. */
export function ExerciseLine({
  session,
  item,
  position,
  onOpen,
}: {
  session: ActiveSession
  item: ItemPlan
  position: number
  onOpen: () => void
}) {
  const exercise = exerciseFor(session, item)
  const target = targetFor(session, item)
  const done = firstOpenSet(session, item) === undefined
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-expanded={false}
      className={`flex min-h-16 w-full items-center gap-3 px-3 py-2 text-left ${
        done ? 'text-soft' : 'frame bg-bg'
      }`}
    >
      <span aria-hidden className="w-6 shrink-0 font-display text-number">
        {position}
      </span>
      <span className="min-w-0 flex-1 break-words">
        {exercise.name}
        <span className="block text-label text-soft">
          {target
            ? describeTarget(target, exercise, session.plan.program.units)
            : prescription(item, item.sets, exercise.tracking === 'time')}
        </span>
      </span>
      <span className="shrink-0">
        {done ? 'Done' : `${setsFor(session, item.item_id).length} of ${rowCount(session, item)}`}
      </span>
    </button>
  )
}

/** The exercise being worked on. The rest of the workout is shown as lines. */
export default function ExerciseCard({
  session,
  item,
  onSwap,
  onFinished,
}: {
  session: ActiveSession
  item: ItemPlan
  onSwap: () => void
  /** The last set is logged and its question is answered. */
  onFinished: () => void
}) {
  const exercise = exerciseFor(session, item)
  const target = targetFor(session, item)
  const last = lastFor(session, item)
  const logged = setsFor(session, item.item_id)
  const units = session.plan.program.units
  const timed = exercise.tracking === 'time'
  const firstOpen = firstOpenSet(session, item)
  const [focused, setFocused] = useState<number | null>(null)
  const current =
    focused !== null && !logged.some((s) => s.setNumber === focused) ? focused : firstOpen
  const stage = item.ladder?.stages.find((s) => s.stage === item.ladder?.current_stage)
  const known = knownExercises(session, item)
  const swapped = isSwapped(session, item)

  const sets = Array.from({ length: rowCount(session, item) }, (_, i): SetView => {
    const number = i + 1
    const set = logged.find((s) => s.setNumber === number)
    const earlier = logged.filter((s) => s.setNumber < number)
    return {
      number,
      logged: set,
      loggedAs: set && set.exerciseId !== exercise.id ? known.get(set.exerciseId) : undefined,
      draft: prefill(item, exercise, target, last, earlier, number),
    }
  })

  return (
    <section aria-label={exercise.name} className="frame-strong flex flex-col gap-3 bg-bg p-3.5">
      <header className="flex items-center justify-between gap-3">
        <h2 className="min-w-0 text-heading font-semibold break-words">{exercise.name}</h2>
        <Button fit onClick={onSwap}>
          Swap
        </Button>
      </header>
      <div>
        <p className="text-label text-soft">
          {prescription(item, target?.sets ?? item.sets, timed)}
          {item.sets < item.planned_sets &&
            (session.plan.program.is_deload ? ', deload' : ', reduced')}
        </p>
        <p className="text-label text-soft">Rest: {restText(restSeconds(item))}</p>
        {swapped && <p className="text-label text-signal">Swapped from {item.exercise.name}</p>}
        {item.ladder && stage && !swapped && (
          <p className="text-label text-soft">
            {item.ladder.name}: stage {stage.stage} of {item.ladder.stages.length}
          </p>
        )}
      </div>
      {!target && !last && exercise.tracking === 'weight_reps' && (
        <p>First time: the weight you enter becomes the baseline.</p>
      )}

      <SetTable
        key={exercise.id}
        exercise={exercise}
        units={units}
        sets={sets}
        current={current}
        askRirFor={session.askRirFor}
        targetRir={item.target_rir}
        onFocus={setFocused}
        onConfirm={(number, draft) => {
          setFocused(null)
          void apply((s) => confirmSet(s, item, number, draft, newId(), new Date()))
        }}
        onRir={(id, rir) => {
          if (firstOpen === undefined) onFinished()
          void apply((s) => setRir(s, id, rir))
        }}
        onDelete={(id) => void apply((s) => removeSet(s, id))}
      />
      <Button onClick={() => void update((s) => addSet(s, item.item_id))}>Add a set</Button>

      {(target || last || item.note) && (
        <div className="flex flex-col gap-3 pt-1 text-long">
          {target && (
            <div>
              <p className="text-signal">Target {describeTarget(target, exercise, units)}</p>
              {target.reason && <p>{target.reason}</p>}
            </div>
          )}
          {last && (
            <div>
              <p className="text-label text-soft">
                Last time,{' '}
                {new Date(last.date + 'T12:00:00').toLocaleDateString(undefined, {
                  day: 'numeric',
                  month: 'long',
                })}
              </p>
              <p>{describeSets(last.sets, exercise, units)}</p>
            </div>
          )}
          {item.note && (
            <div>
              <p className="text-label text-soft">Note</p>
              <p>{item.note}</p>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
