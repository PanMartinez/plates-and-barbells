import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { api, errorText, unwrap, type ExerciseOut } from '../api/client'
import { NumberField, SelectField, TextField, Toggle } from '../ui/fields'
import { Alert, BackLink, BottomNav, ConfirmButton, PageTitle, PrimaryButton } from '../ui/kit'
import { slugify, toDef, uniqueKey, type ExerciseDef } from './draft'
import { useLibrary } from './library'

const NEW: ExerciseDef = {
  id: '',
  name: '',
  muscle_group: '',
  equipment: '',
  tracking: 'weight_reps',
  unilateral: false,
  increment: 2.5,
  loadable: false,
}

export default function ExerciseEditPage() {
  const { exerciseId } = useParams()
  const library = useLibrary()
  const existing = library.data?.find((e) => e.id === exerciseId)
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
      <BackLink to="/plans/exercises">Exercises</BackLink>
      <PageTitle>Exercise</PageTitle>
      {library.isPending && <p>Loading…</p>}
      {library.isError && !library.data && (
        <Alert>Could not load the library. Check the connection.</Alert>
      )}
      {library.data && (existing || exerciseId === 'new') && (
        <Form key={exerciseId} existing={existing} library={library.data} />
      )}
      {library.data && !existing && exerciseId !== 'new' && <Alert>No such exercise.</Alert>}
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}

function Form({ existing, library }: { existing?: ExerciseOut; library: ExerciseOut[] }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [draft, setDraft] = useState<ExerciseDef>(existing ? toDef(existing) : NEW)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const set = (part: Partial<ExerciseDef>) => setDraft({ ...draft, ...part })
  const bodyweight = draft.tracking === 'bodyweight_reps'
  const loaded = draft.tracking === 'weight_reps' || draft.loadable

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      await queryClient.invalidateQueries()
      navigate('/plans/exercises')
    } catch (e) {
      setError(errorText(e))
      setBusy(false)
    }
  }

  function save() {
    const body = {
      ...draft,
      id:
        existing?.key ??
        uniqueKey(
          slugify(draft.name, 'exercise'),
          library.map((e) => e.key),
        ),
      name: draft.name.trim(),
      muscle_group: slugify(draft.muscle_group, 'other'),
      equipment: slugify(draft.equipment, 'other'),
      increment: loaded ? (draft.increment ?? 0) : 0,
      loadable: bodyweight && draft.loadable,
      note: draft.note?.trim() || null,
    }
    void run(async () =>
      unwrap(
        existing
          ? await api.PUT('/exercises/{exercise_id}', {
              params: { path: { exercise_id: existing.id } },
              body,
            })
          : await api.POST('/exercises', { body }),
      ),
    )
  }

  return (
    <>
      <TextField label="Name" value={draft.name} onChange={(name) => set({ name })} />
      <TextField
        label="Muscle group"
        placeholder="back, legs, chest…"
        value={draft.muscle_group.replaceAll('_', ' ')}
        onChange={(muscle_group) => set({ muscle_group })}
      />
      <TextField
        label="Equipment"
        placeholder="barbell, cable…"
        value={draft.equipment.replaceAll('_', ' ')}
        onChange={(equipment) => set({ equipment })}
      />
      <SelectField
        label="Measured in"
        value={draft.tracking}
        options={[
          { value: 'weight_reps', label: 'Weight and reps' },
          { value: 'bodyweight_reps', label: 'Bodyweight reps' },
          { value: 'time', label: 'Time' },
        ]}
        onChange={(tracking) => set({ tracking: tracking as ExerciseDef['tracking'] })}
      />
      {bodyweight && (
        <Toggle
          value={draft.loadable ?? false}
          onChange={(loadable) => set({ loadable, increment: draft.increment || 2.5 })}
        >
          Can take added weight
        </Toggle>
      )}
      {loaded && (
        <NumberField
          label="Smallest weight step"
          decimal
          max={50}
          step={0.25}
          value={draft.increment ?? 0}
          onChange={(increment) => set({ increment })}
        />
      )}
      <Toggle value={draft.unilateral ?? false} onChange={(unilateral) => set({ unilateral })}>
        One side at a time
      </Toggle>
      <TextField label="Note" multiline value={draft.note} onChange={(note) => set({ note })} />
      {error && <Alert>{error}</Alert>}
      <PrimaryButton
        disabled={busy || !draft.name.trim() || !draft.muscle_group.trim()}
        onClick={save}
      >
        Save exercise
      </PrimaryButton>
      {existing && (
        <ConfirmButton
          disabled={busy}
          question="Take this exercise out of the library? Its logged sets are kept."
          confirm="Remove"
          onConfirm={() =>
            void run(async () => {
              const { error: failed, response } = await api.DELETE('/exercises/{exercise_id}', {
                params: { path: { exercise_id: existing.id } },
              })
              if (!response.ok) unwrap({ error: failed ?? {}, response })
            })
          }
        >
          Remove from library
        </ConfirmButton>
      )}
    </>
  )
}
