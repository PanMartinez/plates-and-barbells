import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { api, errorText, unwrap, type ExerciseBrief, type SetOut } from '../api/client'
import { newId } from '../lib/id'
import { useSyncState } from '../offline/sync'
import AnalyzePanel from '../claude/AnalyzePanel'
import {
  Alert,
  BackLink,
  BottomNav,
  Button,
  Choice,
  ConfirmButton,
  ListRow,
  PageTitle,
  Panel,
  PrimaryButton,
  SectionHeader,
} from '../ui/kit'
import Stepper from '../ui/Stepper'
import ReportForm from '../workout/ReportForm'
import Scale, { PAIN } from '../workout/Scale'
import { RIR_CHOICES, describeSet, stepCount, stepWeight } from '../workout/state'
import { useActiveSession } from '../workout/store'
import { groupSets } from './groups'

function SetEditor({
  set,
  exercise,
  isNew,
  busy,
  onSave,
  onDelete,
  onCancel,
}: {
  set: SetOut
  exercise: ExerciseBrief
  isNew: boolean
  busy: boolean
  onSave: (set: SetOut) => void
  onDelete: () => void
  onCancel: () => void
}) {
  const [draft, setDraft] = useState(set)
  const timed = exercise.tracking === 'time'
  const weighted = exercise.tracking === 'weight_reps' || exercise.loadable
  const amount = timed ? 'seconds' : 'reps'
  return (
    <div className="flex flex-col gap-2 frame-signal p-3">
      <p className="text-heading font-semibold">Set {set.set_number}</p>
      {weighted && (
        <>
          <div>
            <Stepper
              label="weight"
              caption
              decimal
              value={draft.weight}
              onChange={(weight) => setDraft({ ...draft, weight })}
              onStep={(d) =>
                setDraft({ ...draft, weight: stepWeight(draft.weight, exercise.increment, d) })
              }
            />
          </div>
        </>
      )}
      <div>
        <Stepper
          label={amount}
          caption
          value={draft[amount]}
          onChange={(value) => setDraft({ ...draft, [amount]: value })}
          onStep={(d) =>
            setDraft({ ...draft, [amount]: stepCount(draft[amount], timed ? 5 : 1, d) })
          }
        />
      </div>
      <p>Reps in reserve</p>
      <div className="grid grid-cols-6 gap-1.5" role="group" aria-label="Reps in reserve">
        {RIR_CHOICES.map((rir) => (
          <Choice
            key={rir}
            compact
            selected={draft.rir === rir}
            onClick={() => setDraft({ ...draft, rir })}
          >
            {rir === 4 ? '4+' : rir}
          </Choice>
        ))}
        <Choice
          compact
          selected={draft.rir === null}
          onClick={() => setDraft({ ...draft, rir: null })}
        >
          None
        </Choice>
      </div>
      <PrimaryButton
        disabled={
          busy ||
          draft[amount] === null ||
          (exercise.tracking === 'weight_reps' && draft.weight === null)
        }
        onClick={() => onSave(draft)}
      >
        Save set
      </PrimaryButton>
      <div className="flex gap-2">
        {!isNew && (
          <Button disabled={busy} onClick={onDelete}>
            Delete
          </Button>
        )}
        <Button onClick={onCancel}>Cancel</Button>
      </div>
    </div>
  )
}

/** One past workout. Corrections reach the targets the next time they are read. */
export default function SessionPage() {
  const { sessionId = '' } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const active = useActiveSession()
  const { waiting } = useSyncState()
  const session = useQuery({
    queryKey: ['session', sessionId],
    queryFn: async () =>
      unwrap(
        await api.GET('/sessions/{session_id}', { params: { path: { session_id: sessionId } } }),
      ),
    // Sets still on this phone would overwrite a correction when they arrive.
    enabled: waiting === 0,
    staleTime: 0,
  })
  const [editing, setEditing] = useState<SetOut | null>(null)
  const [reporting, setReporting] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function run(change: () => Promise<{ error?: unknown; response: Response }>) {
    setBusy(true)
    setError(null)
    try {
      const { error: failed, response } = await change()
      if (!response.ok) unwrap({ error: failed ?? {}, response })
      setEditing(null)
      setReporting(false)
      await queryClient.invalidateQueries()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  const data = waiting === 0 ? session.data : undefined
  const path = { params: { path: { session_id: sessionId } } }
  const setPath = (id: string) => ({
    params: { path: { session_id: sessionId, set_id: id } },
  })
  const exercises = new Map(data?.exercises.map((e) => [e.id, e]))
  const report = data?.report
  const here = active?.sessionId === sessionId

  const setStatus = (status: 'completed' | 'abandoned') =>
    run(() =>
      api.PUT('/sessions/{session_id}', {
        ...path,
        body: {
          template_id: data!.template_id,
          started_at: data!.started_at,
          ended_at: data!.ended_at ?? data!.sets.at(-1)?.performed_at ?? data!.started_at,
          status,
        },
      }),
    )

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
      <BackLink to="/history">History</BackLink>
      <PageTitle>Workout</PageTitle>
      {waiting > 0 && <p>Waiting for your last sets to be saved…</p>}
      {waiting === 0 && session.isPending && <p>Loading…</p>}
      {waiting === 0 && session.isError && !data && (
        <Alert>Could not load the workout. Check the connection.</Alert>
      )}
      {data && (
        <>
          <h2 className="text-heading font-semibold">{data.template_name}</h2>
          <p>
            {new Date(data.started_at).toLocaleString(undefined, {
              dateStyle: 'full',
              timeStyle: 'short',
            })}
            , week {data.program_week}
          </p>
          {data.status === 'abandoned' && <p>Not counted: it has no effect on your targets.</p>}
        </>
      )}
      {data && here && (
        <>
          <p>This workout is still in progress.</p>
          <Button onClick={() => navigate('/workout')}>Resume</Button>
        </>
      )}
      {error && <Alert>{error}</Alert>}

      {data &&
        !here &&
        groupSets(data).map(({ key, exerciseId, sets }) => {
          const exercise = exercises.get(exerciseId)!
          const last = sets.at(-1)!
          return (
            <Panel key={key} title={exercise.name}>
              {[...sets, ...(editing && isAddition(editing, sets) ? [editing] : [])].map((set) =>
                editing?.id === set.id ? (
                  <SetEditor
                    key={set.id}
                    set={set}
                    exercise={exercise}
                    isNew={!sets.some((s) => s.id === set.id)}
                    busy={busy}
                    onCancel={() => setEditing(null)}
                    onDelete={() =>
                      void run(() =>
                        api.DELETE('/sessions/{session_id}/sets/{set_id}', setPath(set.id)),
                      )
                    }
                    onSave={(draft) =>
                      void run(() =>
                        api.PUT('/sessions/{session_id}/sets/{set_id}', {
                          ...setPath(set.id),
                          body: {
                            exercise_id: draft.exercise_id,
                            template_item_id: draft.template_item_id,
                            set_number: draft.set_number,
                            set_type: draft.set_type,
                            weight: draft.weight,
                            reps: draft.reps,
                            seconds: draft.seconds,
                            rir: draft.rir,
                            performed_at: draft.performed_at,
                          },
                        }),
                      )
                    }
                  />
                ) : (
                  <ListRow
                    key={set.id}
                    bright
                    status="done"
                    value={set.rir == null ? '' : `${set.rir === 4 ? '4+' : set.rir} in reserve`}
                    onClick={() => setEditing(set)}
                  >
                    <span className="inline-block w-20 text-soft">Set {set.set_number}</span>
                    <span className="whitespace-nowrap">{describeSet(set, exercise)}</span>
                  </ListRow>
                ),
              )}
              {!editing && (
                <Button
                  onClick={() =>
                    setEditing({ ...last, id: newId(), set_number: last.set_number + 1, rir: null })
                  }
                >
                  Add a set
                </Button>
              )}
            </Panel>
          )
        })}

      {data && !here && (
        <>
          {!reporting && <SectionHeader label="Report" />}
          {reporting ? (
            <>
              <ReportForm
                initial={report ?? undefined}
                muscleGroups={Object.keys(report?.soreness ?? {})}
                saving={busy}
                onSave={(body) =>
                  void run(() => api.PUT('/sessions/{session_id}/report', { ...path, body }))
                }
              />
              <Button onClick={() => setReporting(false)}>Cancel</Button>
            </>
          ) : (
            <>
              {report?.effort != null ? (
                <>
                  <p>
                    {report.pain != null && `Pain ${report.pain}, `}
                    {report.pain != null ? 'effort' : 'Effort'} {report.effort}, energy{' '}
                    {report.energy}, sleep {report.sleep}
                  </p>
                  {report.note && <p className="text-long">{report.note}</p>}
                </>
              ) : (
                <p>No report.</p>
              )}
              <Button onClick={() => setReporting(true)}>
                {report?.effort != null ? 'Edit report' : 'Add report'}
              </Button>
              <Scale
                label="Pain the next day"
                hint="0 is none, 10 is the worst."
                options={PAIN}
                value={report?.pain_next_day ?? null}
                onPick={(pain) =>
                  void run(() =>
                    api.PUT('/sessions/{session_id}/pain-next-day', { ...path, body: { pain } }),
                  )
                }
              />
            </>
          )}
          {data.notes.length > 0 && <SectionHeader label="Notes" />}
          {data.notes.map((note) => (
            <Panel key={note.id} long label={note.source === 'ai' ? 'Claude' : 'You'}>
              <p className="break-words whitespace-pre-wrap">{note.body}</p>
            </Panel>
          ))}
          {data.status === 'completed' && data.template_id && (
            <AnalyzePanel
              sessionId={data.id}
              workout={data.template_name}
              startedAt={data.started_at}
            />
          )}
          {data.status !== 'completed' && (
            <Button disabled={busy} onClick={() => void setStatus('completed')}>
              Count this workout
            </Button>
          )}
          {data.status !== 'abandoned' && (
            <ConfirmButton
              disabled={busy}
              question="Leave this workout out of your targets? You can count it again later."
              confirm="Leave out"
              onConfirm={() => void setStatus('abandoned')}
            >
              Do not count this workout
            </ConfirmButton>
          )}
        </>
      )}
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}

function isAddition(set: SetOut, sets: SetOut[]): boolean {
  const slot = sets[0]!
  return (
    set.exercise_id === slot.exercise_id &&
    set.template_item_id === slot.template_item_id &&
    !sets.some((s) => s.id === set.id)
  )
}
