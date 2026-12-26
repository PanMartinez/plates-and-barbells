import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api, errorText, unwrap } from '../api/client'
import { WEEKDAYS } from '../lib/weekdays'
import { clearDraft } from '../offline/db'
import { NumberField, SelectField, TextField } from '../ui/fields'
import {
  Alert,
  BackLink,
  BottomNav,
  Button,
  ConfirmButton,
  ListRow,
  PageTitle,
  PrimaryButton,
  SectionHeader,
} from '../ui/kit'
import { download } from './download'
import { replaceAt, uniqueKey } from './draft'
import { useEditor } from './PlanEditor'

export default function PlanOverview() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { programId, isNew, plan, dirty, outdated, change, discard } = useEditor()
  const [error, setError] = useState<string | null>(null)
  const ladders = plan.ladders ?? []
  const warmup = plan.warmup ?? []
  const active = queryClient
    .getQueryData<Array<{ id: string; is_active: boolean }>>(['programs'])
    ?.find((p) => p.id === programId)?.is_active

  function addWorkout() {
    const id = uniqueKey(
      `workout_${plan.workouts.length + 1}`,
      plan.workouts.map((w) => w.id),
    )
    const name = `Workout ${plan.workouts.length + 1}`
    change({ workouts: [...plan.workouts, { id, name, optional: false, items: [] }] })
    navigate(`workouts/${plan.workouts.length}`)
  }

  function addLadder() {
    const id = uniqueKey(
      `ladder_${ladders.length + 1}`,
      ladders.map((l) => l.id),
    )
    const name = `Ladder ${ladders.length + 1}`
    change({ ladders: [...ladders, { id, name, advance: 'manual', stages: [] }] })
    navigate(`ladders/${ladders.length}`)
  }

  async function run(action: () => Promise<unknown>, leave: boolean) {
    setError(null)
    try {
      await action()
      await queryClient.invalidateQueries()
      if (leave) navigate('/plans')
    } catch (e) {
      setError(errorText(e))
    }
  }
  const path = { params: { path: { program_id: programId } } }

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pt-5">
      <BackLink to="/plans">Plans</BackLink>
      <PageTitle>{isNew ? 'New plan' : 'Edit plan'}</PageTitle>
      {dirty && <p className="text-signal">Unsaved changes, kept on this device.</p>}
      {outdated && (
        <Alert>
          The saved plan changed after you started this edit. Saving replaces it with this version.
        </Alert>
      )}

      <TextField label="Name" value={plan.name} onChange={(name) => change({ name })} />
      <TextField
        label="Description"
        multiline
        value={plan.description}
        onChange={(description) => change({ description })}
      />
      <TextField
        label="First day of week 1"
        type="date"
        value={plan.start_date}
        onChange={(start_date) => change({ start_date })}
      />
      <NumberField
        label="Weeks"
        min={1}
        max={104}
        value={plan.weeks}
        onChange={(weeks) => change({ weeks })}
      />
      <SelectField
        label="Units"
        value={plan.units ?? 'kg'}
        options={[
          { value: 'kg', label: 'kg' },
          { value: 'lb', label: 'lb' },
        ]}
        onChange={(units) => change({ units: units as 'kg' | 'lb' })}
      />

      <section>
        <SectionHeader label="Workouts" count={plan.workouts.length} />
        {plan.workouts.map((w, i) => (
          <ListRow
            key={w.id}
            status="pending"
            value={w.weekday ? WEEKDAYS[w.weekday] : 'any day'}
            onClick={() => navigate(`workouts/${i}`)}
          >
            {w.name || w.id}
          </ListRow>
        ))}
        <Button onClick={addWorkout}>+ Add workout</Button>
      </section>

      <section>
        <SectionHeader label="Ladders" count={ladders.length} />
        {ladders.map((l, i) => (
          <ListRow
            key={l.id}
            status="pending"
            value={`${l.stages.length} stages`}
            onClick={() => navigate(`ladders/${i}`)}
          >
            {l.name || l.id}
          </ListRow>
        ))}
        <Button onClick={addLadder}>+ Add ladder</Button>
      </section>

      <Button onClick={() => navigate('rules')}>Progression rules</Button>

      <section className="flex flex-col gap-2">
        <SectionHeader label="Warm-up" count={warmup.length} />
        {warmup.map((w, i) => (
          <div key={i} className="flex flex-col gap-2 border-2 border-fg p-3">
            <TextField
              label={`Warm-up ${i + 1}`}
              value={w.name}
              onChange={(name) => change({ warmup: replaceAt(warmup, i, { ...w, name }) })}
            />
            <TextField
              label="How much"
              placeholder="2 x 15"
              value={w.prescription}
              onChange={(prescription) =>
                change({ warmup: replaceAt(warmup, i, { ...w, prescription }) })
              }
            />
            <Button onClick={() => change({ warmup: warmup.filter((_, j) => j !== i) })}>
              Remove
            </Button>
          </div>
        ))}
        <Button onClick={() => change({ warmup: [...warmup, { name: '' }] })}>+ Add warm-up</Button>
      </section>

      {error && <Alert>{error}</Alert>}
      {!isNew && !dirty && (
        <>
          <Button
            onClick={() =>
              void run(async () => {
                const text = unwrap(
                  await api.GET('/programs/{program_id}/export', { ...path, parseAs: 'text' }),
                )
                download(`${plan.id}.training-plan.json`, text as string)
              }, false)
            }
          >
            Export to a file
          </Button>
          {active === false && (
            <>
              <Button
                onClick={() =>
                  void run(
                    async () => unwrap(await api.POST('/programs/{program_id}/activate', path)),
                    true,
                  )
                }
              >
                Make this the active plan
              </Button>
              <ConfirmButton
                question="Delete this plan and its targets? Your logged workouts are kept."
                confirm="Delete"
                onConfirm={() =>
                  void run(async () => {
                    const { error: failed, response } = await api.DELETE(
                      '/programs/{program_id}',
                      path,
                    )
                    if (!response.ok) unwrap({ error: failed ?? {}, response })
                    await clearDraft(programId)
                  }, true)
                }
              >
                Delete this plan
              </ConfirmButton>
            </>
          )}
        </>
      )}
      {(dirty || isNew) && (
        <>
          {dirty && (
            <ConfirmButton
              question="Throw away every unsaved change to this plan?"
              confirm="Discard"
              onConfirm={discard}
            >
              Discard changes
            </ConfirmButton>
          )}
          <PrimaryButton onClick={() => navigate('review')}>Review and save</PrimaryButton>
        </>
      )}
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}
