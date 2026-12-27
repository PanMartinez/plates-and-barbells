import { useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import { enqueue } from '../offline/outbox'
import { useSyncState } from '../offline/sync'
import type { ExerciseBrief, ReportPut } from '../api/client'
import { BottomNav, Button, PageTitle, Panel, SectionHeader } from '../ui/kit'
import QuickPain from '../pains/QuickPain'
import { reportWrite } from './report'
import ReportForm from './ReportForm'
import { describeSets, exerciseFor, type ActiveSession, type LocalSet } from './state'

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

/** Shown after finishing: the short report, then on to the next targets. */
export default function DonePage() {
  const { sessionId } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const session = (location.state as { session?: ActiveSession } | null)?.session
  const { waiting, online } = useSyncState()
  const [saving, setSaving] = useState(false)

  const next = () =>
    session
      ? navigate(`/targets/${session.templateId}`, {
          replace: true,
          state: { done: { id: sessionId!, startedAt: session.startedAt } },
        })
      : navigate('/', { replace: true })

  async function save(report: ReportPut) {
    setSaving(true)
    await enqueue(reportWrite(sessionId!, report))
    next()
  }

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
      <PageTitle>Workout done</PageTitle>
      <p>
        {waiting === 0
          ? 'Every set is saved on the server.'
          : online
            ? 'Saving the last sets…'
            : `${waiting} writes are saved on this phone and will sync when you are online.`}
      </p>
      <ReportForm
        muscleGroups={session?.plan.soreness_groups ?? []}
        saving={saving}
        onSave={(report) => void save(report)}
      />
      <Button onClick={next}>Skip the report</Button>
      <QuickPain />

      {session && session.sets.length > 0 && (
        <>
          <SectionHeader label="What you did" count={`${session.sets.length} sets`} />
          {byExercise(session).map(({ exercise, sets }) => (
            <Panel key={exercise.id} title={exercise.name}>
              <p className="text-long">
                {describeSets(sets, exercise, session.plan.program.units)}
              </p>
            </Panel>
          ))}
        </>
      )}
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}
