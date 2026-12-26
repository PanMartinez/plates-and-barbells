import { Navigate, useNavigate, useParams } from 'react-router'
import { NumberField, SelectField, TextField, Toggle } from '../ui/fields'
import { BackLink, BottomNav, Button, ConfirmButton, PageTitle, SectionHeader } from '../ui/kit'
import { moveBy, renumber, replaceAt, type Stage } from './draft'
import { exerciseOptions } from './library'
import { useEditor } from './PlanEditor'

export default function LadderEditor() {
  const { index = '0' } = useParams()
  const navigate = useNavigate()
  const { programId, plan, library, change } = useEditor()
  const at = Number(index)
  const ladders = plan.ladders ?? []
  const ladder = ladders[at]
  if (!ladder) return <Navigate to=".." relative="path" replace />

  const back = `/plans/${programId}`
  const options = exerciseOptions(library, plan)
  const update = (part: Partial<typeof ladder>) =>
    change({ ladders: replaceAt(ladders, at, { ...ladder, ...part }) })
  const setStages = (stages: Stage[]) => update({ stages: renumber(stages) })
  const setStage = (i: number, part: Partial<Stage>) =>
    setStages(replaceAt(ladder.stages, i, { ...ladder.stages[i]!, ...part }))
  const users = plan.workouts.filter((w) => w.items.some((i) => i.ladder === ladder.id))
  const inPainRule = plan.rules?.pain_hold?.applies_to_ladder === ladder.id
  const usedBy = [...users.map((w) => w.name), ...(inPainRule ? ['the pain rule'] : [])]

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pt-5">
      <BackLink to={back}>Plan</BackLink>
      <PageTitle>Ladder</PageTitle>
      <p>One slot whose exercise changes by stage. The app offers each move; you confirm it.</p>
      <TextField label="Name" value={ladder.name} onChange={(name) => update({ name })} />
      <TextField label="Note" multiline value={ladder.note} onChange={(note) => update({ note })} />

      <SectionHeader label="Stages" count={ladder.stages.length} />
      {ladder.stages.map((stage, i) => (
        <section key={i} className="flex flex-col gap-3 border-2 border-fg p-3">
          <SelectField
            label={`Stage ${i + 1}`}
            value={stage.exercise}
            options={options}
            onChange={(exercise) => setStage(i, { exercise })}
          />
          <NumberField
            label="From week"
            min={1}
            max={plan.weeks}
            value={stage.earliest_week ?? 1}
            onChange={(earliest_week) => setStage(i, { earliest_week })}
          />
          <Toggle
            value={stage.optional ?? false}
            onChange={(optional) => setStage(i, { optional })}
          >
            Optional stage
          </Toggle>
          <TextField label="Note" value={stage.note} onChange={(note) => setStage(i, { note })} />
          <div className="flex gap-2">
            <Button onClick={() => setStages(moveBy(ladder.stages, i, -1))}>Up</Button>
            <Button onClick={() => setStages(moveBy(ladder.stages, i, 1))}>Down</Button>
            <Button onClick={() => setStages(ladder.stages.filter((_, j) => j !== i))}>
              Remove
            </Button>
          </div>
        </section>
      ))}
      <Button
        disabled={options.length === 0}
        onClick={() =>
          setStages([
            ...ladder.stages,
            {
              stage: 0,
              earliest_week: ladder.stages.at(-1)?.earliest_week ?? 1,
              exercise: options[0]!.value,
              optional: false,
            },
          ])
        }
      >
        + Add stage
      </Button>
      {usedBy.length > 0 ? (
        <p>To remove this ladder, first take it out of: {usedBy.join(', ')}.</p>
      ) : (
        <ConfirmButton
          question="Remove this ladder from the plan?"
          confirm="Remove"
          onConfirm={() => {
            navigate(back, { replace: true })
            change({ ladders: ladders.filter((_, j) => j !== at) })
          }}
        >
          Remove ladder
        </ConfirmButton>
      )}
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}
