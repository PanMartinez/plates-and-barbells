import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useLocation, useParams } from 'react-router'
import {
  api,
  errorText,
  unwrap,
  type ItemPlan,
  type LadderMove,
  type SuggestionOut,
} from '../api/client'
import AnalyzePanel from '../claude/AnalyzePanel'
import { useSyncState } from '../offline/sync'
import { Alert, BottomNav, Button, PageTitle, Panel, PrimaryButton } from '../ui/kit'
import Stepper from '../ui/Stepper'
import { fetchPlan } from './plans'
import { describeSet, describeTarget, stepCount, stepWeight } from './state'

type Draft = { weight: number | null; sets: number; reps: number | null; seconds: number | null }

function TargetEditor({
  item,
  units,
  busy,
  onSave,
  onCancel,
}: {
  item: ItemPlan
  units: string
  busy: boolean
  onSave: (draft: Draft) => void
  onCancel: () => void
}) {
  const { target } = item
  const exercise = item.swap?.exercise ?? item.exercise
  const timed = exercise.tracking === 'time'
  const weighted = exercise.tracking === 'weight_reps' || exercise.loadable
  const [draft, setDraft] = useState<Draft>({
    weight: target?.weight ?? null,
    sets: target?.sets ?? item.sets,
    reps: timed ? null : (target?.reps ?? item.rep_min),
    seconds: timed ? (target?.seconds ?? item.seconds) : null,
  })
  const amount = timed ? 'seconds' : 'reps'
  const step = timed ? 5 : 1
  return (
    <>
      {weighted && (
        <>
          <p>Weight, {units}</p>
          <Stepper
            label="weight"
            decimal
            value={draft.weight}
            onChange={(weight) => setDraft({ ...draft, weight })}
            onStep={(d) =>
              setDraft({ ...draft, weight: stepWeight(draft.weight, exercise.increment, d) })
            }
          />
        </>
      )}
      <p>{amount}</p>
      <Stepper
        label={amount}
        value={draft[amount]}
        onChange={(value) =>
          setDraft({ ...draft, [amount]: value == null ? null : Math.round(value) })
        }
        onStep={(d) =>
          setDraft({ ...draft, [amount]: Math.max(1, stepCount(draft[amount], step, d)) })
        }
      />
      <p>Sets</p>
      <Stepper
        label="sets"
        value={draft.sets}
        onChange={(sets) => setDraft({ ...draft, sets: Math.max(1, Math.round(sets ?? 1)) })}
        onStep={(d) => setDraft({ ...draft, sets: Math.max(1, stepCount(draft.sets, 1, d)) })}
      />
      <div className="flex gap-2">
        <Button onClick={onCancel}>Cancel</Button>
        <PrimaryButton
          stripe={false}
          disabled={busy || !draft[amount]}
          onClick={() => onSave(draft)}
        >
          Save
        </PrimaryButton>
      </div>
    </>
  )
}

/** What Claude proposes. Nothing changes until the user takes it. */
function Suggestion({
  suggestion,
  units,
  busy,
  onAccept,
  onDismiss,
}: {
  suggestion: SuggestionOut
  units: string
  busy: boolean
  onAccept: () => void
  onDismiss: () => void
}) {
  return (
    <div className="flex flex-col gap-2 border-t-2 border-dashed border-fg pt-2">
      <p className="text-signal">
        Claude suggests {describeTarget(suggestion, suggestion.exercise, units)}
      </p>
      {suggestion.is_swap && <p>Next time only, instead: {suggestion.exercise.name}</p>}
      <p>{suggestion.reason}</p>
      <div className="flex gap-2">
        <Button disabled={busy} onClick={onDismiss}>
          Dismiss
        </Button>
        <Button disabled={busy} onClick={onAccept}>
          Use this
        </Button>
      </div>
    </div>
  )
}

function StageMove({
  move,
  current,
  units,
  busy,
  onMove,
}: {
  move: LadderMove
  current: number
  units: string
  busy: boolean
  onMove: (weight: number | null) => void
}) {
  const [weight, setWeight] = useState(move.weight)
  const weighted = move.exercise.tracking === 'weight_reps' || move.exercise.loadable
  const up = move.stage > current
  return (
    <div className="flex flex-col gap-2 border-t-2 border-dashed border-fg pt-2">
      <p className="text-signal">
        {up ? 'Next stage' : 'Previous stage'}: {move.exercise.name}
      </p>
      <p>{move.reason}</p>
      {up && weighted && (
        <>
          <p>First weight, {units} (optional)</p>
          <Stepper
            label="first weight"
            decimal
            value={weight}
            onChange={setWeight}
            onStep={(d) => setWeight(stepWeight(weight, move.exercise.increment, d))}
          />
        </>
      )}
      <Button disabled={busy} onClick={() => onMove(up && weighted ? weight : null)}>
        {up ? 'Move up' : 'Step back'} to stage {move.stage}
      </Button>
    </div>
  )
}

/** The proposed targets for a workout's next time: accept them all, or change any of them. */
export default function TargetsPage() {
  const { templateId = '' } = useParams()
  const done = (useLocation().state as { done?: { id: string; startedAt: string } } | null)?.done
  const queryClient = useQueryClient()
  const { waiting, online } = useSyncState()
  // Targets are worked out on the server, so everything logged must reach it first.
  const plan = useQuery({
    queryKey: ['plan', templateId],
    queryFn: () => fetchPlan(templateId),
    enabled: waiting === 0,
    staleTime: 0,
  })
  const [editing, setEditing] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function run(change: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await change()
      setEditing(null)
    } catch (e) {
      setError(errorText(e))
    } finally {
      await queryClient.invalidateQueries({ queryKey: ['plan', templateId] })
      void queryClient.invalidateQueries({ queryKey: ['today'] })
      setBusy(false)
    }
  }

  const data = waiting === 0 ? plan.data : undefined
  const units = data?.program.units ?? 'kg'
  // Where Claude suggests something, that is what "accept all" takes.
  const suggested = (data?.items ?? []).filter((i) => i.suggestion).length
  const proposed = (data?.items ?? []).flatMap((i) => {
    if (i.suggestion) return [i.suggestion.id]
    return i.target?.status === 'proposed' ? [i.target.id] : []
  })
  const accept = (ids: string[]) =>
    run(async () => unwrap(await api.POST('/targets/accept', { body: { ids } })))
  const dismiss = (id: string) =>
    run(async () => {
      const { error: failed, response } = await api.POST('/targets/dismiss', {
        body: { ids: [id] },
      })
      if (!response.ok) unwrap({ error: failed ?? {}, response })
    })

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pt-5">
      <PageTitle>Next time</PageTitle>
      {waiting > 0 && (
        <p>
          {online
            ? 'Saving the workout. Targets appear once the server has it.'
            : 'Offline. Your workout is saved on this phone; new targets appear when you are back online.'}
        </p>
      )}
      {waiting === 0 && plan.isPending && <p>Working out targets…</p>}
      {waiting === 0 && plan.isError && !data && (
        <Alert>Could not load the targets. Check the connection.</Alert>
      )}
      {data && <h2 className="text-secondary">{data.template.name}</h2>}
      {data?.pain_hold && <Alert>Pressing load is held: {data.pain_hold}</Alert>}

      {data?.items.map((item) => (
        <Panel key={item.item_id} label={item.exercise.name}>
          {editing === item.item_id ? (
            <TargetEditor
              item={item}
              units={units}
              busy={busy}
              onCancel={() => setEditing(null)}
              onSave={(body) =>
                void run(async () =>
                  unwrap(
                    await api.PUT('/items/{item_id}/target', {
                      params: { path: { item_id: item.item_id } },
                      body,
                    }),
                  ),
                )
              }
            />
          ) : (
            <>
              <div className="flex items-start justify-between gap-2">
                <div>
                  {item.target ? (
                    <>
                      <p className="text-secondary text-signal">
                        {describeTarget(item.target, item.swap?.exercise ?? item.exercise, units)}
                      </p>
                      {item.swap && <p>Next time only, instead: {item.swap.exercise.name}</p>}
                      <p>{item.target.reason}</p>
                      {item.target.status === 'accepted' && <p>[X] Accepted</p>}
                    </>
                  ) : (
                    <p>Not done yet: your first session sets the baseline.</p>
                  )}
                </div>
                <Button
                  fit
                  aria-label={`Edit ${item.exercise.name}`}
                  onClick={() => setEditing(item.item_id)}
                >
                  Edit
                </Button>
              </div>
              {item.last_time && (
                <p>
                  Last: {item.last_time.sets.map((s) => describeSet(s, item.exercise)).join(' · ')}
                </p>
              )}
            </>
          )}
          {item.swap && editing !== item.item_id && (
            <Button disabled={busy} onClick={() => void dismiss(item.target!.id)}>
              Back to {item.exercise.name}
            </Button>
          )}
          {item.suggestion && editing !== item.item_id && (
            <Suggestion
              suggestion={item.suggestion}
              units={units}
              busy={busy}
              onAccept={() => void accept([item.suggestion!.id])}
              onDismiss={() => void dismiss(item.suggestion!.id)}
            />
          )}
          {item.ladder?.move && (
            <StageMove
              key={item.ladder.move.stage}
              move={item.ladder.move}
              current={item.ladder.current_stage}
              units={units}
              busy={busy}
              onMove={(weight) =>
                void run(async () =>
                  unwrap(
                    await api.PUT('/ladders/{ladder_id}/stage', {
                      params: { path: { ladder_id: item.ladder!.id } },
                      body: { stage: item.ladder!.move!.stage, weight },
                    }),
                  ),
                )
              }
            />
          )}
        </Panel>
      ))}

      {data && done && (
        <AnalyzePanel sessionId={done.id} workout={data.template.name} startedAt={done.startedAt} />
      )}

      <div className="flex-1" />
      {error && <Alert>{error}</Alert>}
      {proposed.length > 0 && editing === null && (
        <PrimaryButton disabled={busy} onClick={() => void accept(proposed)}>
          Accept all {proposed.length}
          {suggested > 0 && `, ${suggested} from Claude`}
        </PrimaryButton>
      )}
      <BottomNav />
    </main>
  )
}
