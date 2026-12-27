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
import { Alert, BottomNav, Button, Panel, PrimaryButton } from '../ui/kit'
import ScreenHeader from '../ui/ScreenHeader'
import Stepper from '../ui/Stepper'
import { fetchPlan } from './plans'
import { describeSets, describeTarget, stepCount, stepWeight } from './state'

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
          <Stepper
            label="weight"
            caption={`Weight, ${units}`}
            decimal
            value={draft.weight}
            onChange={(weight) => setDraft({ ...draft, weight })}
            onStep={(d) =>
              setDraft({ ...draft, weight: stepWeight(draft.weight, exercise.increment, d) })
            }
          />
        </>
      )}
      <Stepper
        label={amount}
        caption
        value={draft[amount]}
        onChange={(value) =>
          setDraft({ ...draft, [amount]: value == null ? null : Math.round(value) })
        }
        onStep={(d) =>
          setDraft({ ...draft, [amount]: Math.max(1, stepCount(draft[amount], step, d)) })
        }
      />
      <Stepper
        label="sets"
        caption
        value={draft.sets}
        onChange={(sets) => setDraft({ ...draft, sets: Math.max(1, Math.round(sets ?? 1)) })}
        onStep={(d) => setDraft({ ...draft, sets: Math.max(1, stepCount(draft.sets, 1, d)) })}
      />
      <div className="flex gap-2">
        <Button onClick={onCancel}>Cancel</Button>
        <PrimaryButton disabled={busy || !draft[amount]} onClick={() => onSave(draft)}>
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
    <div className="flex flex-col gap-3 border-[1.5px] border-dashed border-signal p-3.5">
      <p className="font-semibold">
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
    <div className="flex flex-col gap-3 border-[1.5px] border-dashed border-signal p-3.5">
      <p className="font-semibold">
        {up ? 'Next stage' : 'Previous stage'}: {move.exercise.name}
      </p>
      <p>{move.reason}</p>
      {up && weighted && (
        <>
          <Stepper
            label="first weight"
            caption={`First weight, ${units} (optional)`}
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
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
      <ScreenHeader title="Next time" />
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
      {data && <p>{data.template.name}</p>}
      {data?.pain_hold && (
        <Panel long strong title="Pressing is on hold">
          <p>{data.pain_hold}</p>
        </Panel>
      )}

      {data?.items.map((item) => (
        <Panel
          key={item.item_id}
          long
          title={item.exercise.name}
          action={
            editing !== item.item_id && (
              <Button
                fit
                aria-label={`Edit ${item.exercise.name}`}
                onClick={() => setEditing(item.item_id)}
              >
                Edit
              </Button>
            )
          }
        >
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
              {item.target ? (
                <>
                  <p className="font-display text-number text-signal">
                    {describeTarget(item.target, item.swap?.exercise ?? item.exercise, units)}
                  </p>
                  {item.swap && <p>Next time only, instead: {item.swap.exercise.name}</p>}
                  <p>{item.target.reason}</p>
                  {item.target.status === 'accepted' && (
                    <p className="text-label text-soft">
                      <span aria-hidden>[X] </span>Accepted
                    </p>
                  )}
                </>
              ) : (
                <p>Not done yet: your first session sets the baseline.</p>
              )}
              {item.last_time && (
                <div>
                  <p className="text-label text-soft">Last time</p>
                  <p>{describeSets(item.last_time.sets, item.exercise, units)}</p>
                </div>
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
        <div className="sticky bottom-above-nav z-10 -mx-4 border-t border-line bg-bg px-4 py-3">
          <PrimaryButton disabled={busy} onClick={() => void accept(proposed)}>
            Accept all {proposed.length}
            {suggested > 0 && `, ${suggested} from Claude`}
          </PrimaryButton>
        </div>
      )}
      <BottomNav />
    </main>
  )
}
