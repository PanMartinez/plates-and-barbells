import { useState } from 'react'
import { Navigate, useNavigate, useParams } from 'react-router'
import { restText } from '../lib/text'
import { WEEKDAYS } from '../lib/weekdays'
import { NumberField, SelectField, TextField, Toggle, type Option } from '../ui/fields'
import {
  BackLink,
  BottomNav,
  Button,
  ConfirmButton,
  ListRow,
  PageTitle,
  SectionHeader,
} from '../ui/kit'
import { DEFAULT_REST_SECONDS } from '../workout/state'
import { moveBy, prescription, replaceAt, withExercise, type Item } from './draft'
import { exerciseOptions } from './library'
import { useEditor } from './PlanEditor'

const LADDER = 'ladder:'

export default function WorkoutEditor() {
  const { index = '0' } = useParams()
  const navigate = useNavigate()
  const { programId, plan, library, change } = useEditor()
  const [open, setOpen] = useState<number | null>(null)
  const at = Number(index)
  const workout = plan.workouts[at]
  if (!workout) return <Navigate to=".." relative="path" replace />

  const back = `/plans/${programId}`
  const exercises = exerciseOptions(library, plan)
  const names = new Map(exercises.map((o) => [o.value, o.label]))
  const ladders = plan.ladders ?? []
  const slots: Option[] = [
    ...ladders.map((l) => ({ value: LADDER + l.id, label: l.name, group: 'ladders' })),
    ...exercises,
  ]

  const update = (part: Partial<typeof workout>) =>
    change({ workouts: replaceAt(plan.workouts, at, { ...workout, ...part }) })
  const setItem = (i: number, item: Item) => update({ items: replaceAt(workout.items, i, item) })
  const define = (key: string) =>
    library.find((e) => e.key === key) ?? plan.exercises.find((e) => e.id === key)!

  function pick(item: Item, value: string): Item {
    if (value.startsWith(LADDER)) {
      const ladder = value.slice(LADDER.length)
      const first = ladders.find((l) => l.id === ladder)?.stages[0]?.exercise
      const shaped = first ? withExercise(item, define(first), first) : item
      return { ...shaped, exercise: null, ladder }
    }
    return withExercise(item, define(value), value)
  }

  function addItem() {
    const first = slots[0]
    if (!first) return
    const fresh: Item = {
      sets: 3,
      reps: [8, 12],
      rest_seconds: DEFAULT_REST_SECONDS,
      per_side: false,
      alternatives: [],
    }
    update({ items: [...workout!.items, pick(fresh, first.value)] })
    setOpen(workout!.items.length)
  }

  const title = (item: Item) =>
    item.ladder
      ? (ladders.find((l) => l.id === item.ladder)?.name ?? item.ladder)
      : (names.get(item.exercise ?? '') ?? item.exercise)

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
      <BackLink to={back}>Plan</BackLink>
      <PageTitle>Workout</PageTitle>
      <TextField label="Name" value={workout.name} onChange={(name) => update({ name })} />
      <SelectField
        label="Day"
        value={workout.weekday ?? ''}
        options={[
          { value: '', label: 'Any day' },
          ...Object.entries(WEEKDAYS).map(([value, label]) => ({ value, label })),
        ]}
        onChange={(day) => update({ weekday: (day || null) as typeof workout.weekday })}
      />
      <Toggle value={workout.optional ?? false} onChange={(optional) => update({ optional })}>
        Optional workout
      </Toggle>

      <SectionHeader label="Exercises" count={workout.items.length} />
      {workout.items.map((item, i) =>
        open === i ? (
          <ItemEditor
            key={i}
            item={item}
            title={title(item) ?? ''}
            slots={slots}
            exercises={exercises}
            planRir={plan.rules?.target_rir ?? 2}
            onPick={(value) => setItem(i, pick(item, value))}
            onChange={(part) => setItem(i, { ...item, ...part })}
            onMove={(by) => {
              update({ items: moveBy(workout.items, i, by) })
              setOpen(Math.min(workout.items.length - 1, Math.max(0, i + by)))
            }}
            onRemove={() => {
              update({ items: workout.items.filter((_, j) => j !== i) })
              setOpen(null)
            }}
            onClose={() => setOpen(null)}
          />
        ) : (
          <ListRow
            key={i}
            value={
              <>
                {prescription(item)}
                <span className="block">
                  Rest: {restText(item.rest_seconds ?? DEFAULT_REST_SECONDS)}
                </span>
              </>
            }
            onClick={() => setOpen(i)}
          >
            {title(item)}
          </ListRow>
        ),
      )}
      <Button onClick={addItem} disabled={slots.length === 0}>
        Add exercise
      </Button>
      {slots.length === 0 && <p>The exercise library is empty. Add exercises there first.</p>}

      <ConfirmButton
        question="Remove this workout from the plan? Past sessions are kept."
        confirm="Remove"
        onConfirm={() => {
          navigate(back, { replace: true })
          change({ workouts: plan.workouts.filter((_, j) => j !== at) })
        }}
      >
        Remove workout
      </ConfirmButton>
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}

function ItemEditor({
  item,
  title,
  slots,
  exercises,
  planRir,
  onPick,
  onChange,
  onMove,
  onRemove,
  onClose,
}: {
  item: Item
  title: string
  slots: Option[]
  exercises: Option[]
  planRir: number
  onPick: (value: string) => void
  onChange: (part: Partial<Item>) => void
  onMove: (by: 1 | -1) => void
  onRemove: () => void
  onClose: () => void
}) {
  const alternatives = item.alternatives ?? []
  const free = exercises.filter((o) => o.value !== item.exercise && !alternatives.includes(o.value))
  return (
    <section className="flex flex-col gap-3 frame-signal p-3" aria-label={title}>
      <SelectField
        label="Exercise or ladder"
        value={item.ladder ? LADDER + item.ladder : (item.exercise ?? '')}
        options={slots}
        onChange={onPick}
      />
      <NumberField
        label="Sets"
        min={1}
        max={20}
        value={item.sets}
        onChange={(sets) => onChange({ sets })}
      />
      {item.reps ? (
        <>
          <NumberField
            label="Reps from"
            min={1}
            max={100}
            value={item.reps[0]}
            onChange={(low) => onChange({ reps: [low, Math.max(low, item.reps![1])] })}
          />
          <NumberField
            label="Reps to"
            min={item.reps[0]}
            max={100}
            value={item.reps[1]}
            onChange={(high) => onChange({ reps: [item.reps![0], high] })}
          />
        </>
      ) : (
        <NumberField
          label="Seconds"
          min={5}
          max={3600}
          step={5}
          value={item.seconds ?? 30}
          onChange={(seconds) => onChange({ seconds })}
        />
      )}
      <NumberField
        label="Rest after a set, s"
        max={900}
        step={15}
        value={item.rest_seconds ?? DEFAULT_REST_SECONDS}
        onChange={(rest_seconds) => onChange({ rest_seconds })}
      />
      <SelectField
        label="Reps in reserve"
        value={item.rir == null ? '' : String(item.rir)}
        options={[
          { value: '', label: `Plan setting (${planRir})` },
          ...[0, 1, 2, 3, 4].map((n) => ({ value: String(n), label: n === 4 ? '4+' : String(n) })),
        ]}
        onChange={(value) => onChange({ rir: value === '' ? null : Number(value) })}
      />
      <Toggle value={item.per_side ?? false} onChange={(per_side) => onChange({ per_side })}>
        Per side
      </Toggle>
      <SelectField
        label={`Alternatives (${alternatives.length})`}
        value=""
        options={[{ value: '', label: 'Add an alternative' }, ...free]}
        onChange={(key) => key && onChange({ alternatives: [...alternatives, key] })}
      />
      {alternatives.map((key) => (
        <Button
          key={key}
          onClick={() => onChange({ alternatives: alternatives.filter((a) => a !== key) })}
        >
          Remove {exercises.find((o) => o.value === key)?.label ?? key}
        </Button>
      ))}
      <TextField label="Note" multiline value={item.note} onChange={(note) => onChange({ note })} />
      <div className="flex gap-2">
        <Button onClick={() => onMove(-1)}>Up</Button>
        <Button onClick={() => onMove(1)}>Down</Button>
        <Button onClick={onRemove}>Remove</Button>
      </div>
      <Button onClick={onClose}>Close</Button>
    </section>
  )
}
