import { useEffect, useMemo, useState } from 'react'
import { api, type ExerciseBrief, type ItemPlan, type LastPerformance } from '../api/client'
import { loadLibrary } from '../offline/db'
import { sentence } from '../lib/text'
import { Button, Input, ListRow, SectionHeader } from '../ui/kit'
import { exerciseFor, swapExercise, type ActiveSession } from './state'
import { update } from './store'

async function lastPerformance(
  exerciseId: string,
  sessionId: string,
): Promise<LastPerformance | null> {
  try {
    const { data } = await api.GET('/exercises/{exercise_id}/last', {
      params: { path: { exercise_id: exerciseId }, query: { exclude_session: sessionId } },
    })
    return data ?? null
  } catch {
    return null // offline: the swap still works, just without "last time"
  }
}

/** Swap to a listed alternative, back to the planned exercise, or to anything in the library. */
export default function SwapSheet({
  session,
  item,
  onClose,
}: {
  session: ActiveSession
  item: ItemPlan
  onClose: () => void
}) {
  const [library, setLibrary] = useState<ExerciseBrief[]>([])
  const [query, setQuery] = useState('')
  const current = exerciseFor(session, item)

  useEffect(() => {
    void loadLibrary().then(setLibrary)
  }, [])

  const ladderOptions = item.ladder?.stages.map((s) => s.exercise) ?? []
  const listed = [item.exercise, ...item.alternatives, ...ladderOptions].filter(
    (e, i, all) => all.findIndex((x) => x.id === e.id) === i,
  )
  const matches = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return []
    return library
      .filter((e) => !listed.some((l) => l.id === e.id))
      .filter((e) => e.name.toLowerCase().includes(q) || e.muscle_group.includes(q))
      .slice(0, 20)
  }, [library, listed, query])

  async function choose(exercise: ExerciseBrief) {
    const last =
      exercise.id === item.exercise.id
        ? null
        : await lastPerformance(exercise.id, session.sessionId)
    await update((s) => swapExercise(s, item, exercise, last))
    onClose()
  }

  const option = (exercise: ExerciseBrief, label?: string) => (
    <li key={exercise.id}>
      <ListRow
        status={exercise.id === current.id ? 'current' : 'pending'}
        onClick={() => void choose(exercise)}
        value={sentence(label ?? exercise.muscle_group)}
      >
        {exercise.name}
      </ListRow>
    </li>
  )

  return (
    <div className="fixed inset-0 z-20 flex flex-col justify-end bg-bg/80" onClick={onClose}>
      <div
        className="mx-auto flex max-h-[85dvh] w-full max-w-md flex-col gap-3 overflow-y-auto border-t-2 border-fg bg-bg p-4 pb-safe"
        onClick={(e) => e.stopPropagation()}
      >
        <h2>
          <SectionHeader label={`Swap ${item.exercise.name}`} count={listed.length} />
        </h2>
        <ul>
          {listed.map((e) =>
            option(
              e,
              e.id === item.exercise.id
                ? 'planned'
                : item.alternatives.some((a) => a.id === e.id)
                  ? 'alternative'
                  : 'ladder stage',
            ),
          )}
        </ul>
        <div className="shrink-0">
          <Input
            placeholder="Search the exercise library"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <ul>{matches.map((e) => option(e))}</ul>
        <div className="shrink-0">
          <Button onClick={onClose}>Cancel</Button>
        </div>
      </div>
    </div>
  )
}
