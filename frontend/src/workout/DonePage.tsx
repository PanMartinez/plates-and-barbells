import { Link, useLocation } from 'react-router'
import { useSyncState } from '../offline/sync'
import type { ExerciseBrief } from '../api/client'
import { describeSet, exerciseFor, type ActiveSession, type LocalSet } from './state'

/** Sets grouped by the exercise actually done, in the order they were done. */
function byExercise(session: ActiveSession): Array<{ exercise: ExerciseBrief; sets: LocalSet[] }> {
  const known = new Map<string, ExerciseBrief>()
  for (const item of session.plan.items) {
    for (const e of [
      item.exercise,
      exerciseFor(session, item),
      ...item.alternatives,
      ...(item.ladder?.stages.map((s) => s.exercise) ?? []),
    ]) {
      known.set(e.id, e)
    }
  }
  const groups = new Map<string, { exercise: ExerciseBrief; sets: LocalSet[] }>()
  for (const set of [...session.sets].sort((a, b) => a.performedAt.localeCompare(b.performedAt))) {
    const exercise = known.get(set.exerciseId)
    if (!exercise) continue
    const group = groups.get(set.exerciseId) ?? { exercise, sets: [] }
    group.sets.push(set)
    groups.set(set.exerciseId, group)
  }
  return [...groups.values()]
}

/** Shown after finishing. The post-workout report and next targets arrive in milestone 3. */
export default function DonePage() {
  const location = useLocation()
  const session = (location.state as { session?: ActiveSession } | null)?.session
  const { waiting, online } = useSyncState()

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 p-5 pb-safe">
      <h1 className="text-3xl font-semibold">Workout done</h1>
      <p className="text-neutral-400">
        {waiting === 0
          ? 'Every set is saved on the server.'
          : online
            ? 'Saving the last sets…'
            : `${waiting} writes are saved on this phone and will sync when you are online.`}
      </p>
      {session && (
        <ul className="flex flex-col gap-2">
          {byExercise(session).map(({ exercise, sets }) => (
            <li key={exercise.id} className="rounded-xl bg-neutral-900 p-3">
              <p className="font-medium">{exercise.name}</p>
              <p className="text-sm tabular-nums text-neutral-400">
                {sets.map((s) => describeSet(s, exercise)).join(' · ')}
              </p>
            </li>
          ))}
        </ul>
      )}
      <Link
        to="/"
        className="mt-auto flex h-14 items-center justify-center rounded-2xl bg-neutral-800 font-semibold"
      >
        Home
      </Link>
    </main>
  )
}
