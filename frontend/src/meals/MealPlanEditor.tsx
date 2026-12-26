import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { api, errorText, unwrap, type MealPlanDetail, type RecipeOut } from '../api/client'
import { WEEKDAYS } from '../lib/weekdays'
import { clearDraft, loadDraft, saveDraft, type StoredDraft } from '../offline/db'
import { download } from '../plans/download'
import { moveBy, replaceAt } from '../plans/draft'
import { NumberField, SelectField, TextField, Toggle } from '../ui/fields'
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
import { useRecipes } from './library'
import {
  finalizePlan,
  sumMacros,
  toPlanDef,
  weekdayOf,
  type Day,
  type MealPlanDef,
  type Weekday,
} from './meals'
import { MacroLine } from './MenuPage'
import { DayPicker } from './parts'
import { NOT_SENT, allSent } from './store'

const EMPTY: MealPlanDef = { name: '', days: [], prep_sessions: [], notes: [] }
const SLOTS = ['breakfast', 'lunch', 'snack', 'dinner']
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

export default function MealPlanEditor() {
  const { planId = 'new' } = useParams()
  const recipes = useRecipes()
  const loaded = useQuery({
    queryKey: ['meal-plan-editor', planId],
    queryFn: async () => ({
      detail:
        planId === 'new'
          ? null
          : unwrap(
              await api.GET('/meal-plans/{meal_plan_id}', {
                params: { path: { meal_plan_id: planId } },
              }),
            ),
      draft: await loadDraft<MealPlanDef>(`meal:${planId}`),
    }),
    // Read once per visit: a refresh in the background must not disturb an edit.
    staleTime: Infinity,
    gcTime: 0,
  })
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pt-5">
      <BackLink to="/meals/plans">Meal plans</BackLink>
      <PageTitle>Meal plan</PageTitle>
      {loaded.data && recipes.data ? (
        <Editing
          key={planId}
          planId={planId}
          detail={loaded.data.detail}
          stored={loaded.data.draft}
          recipes={recipes.data}
        />
      ) : loaded.isError || recipes.isError ? (
        <Alert>Could not load the meal plan. Check the connection.</Alert>
      ) : (
        <p>Loading…</p>
      )}
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}

function Editing({
  planId,
  detail,
  stored,
  recipes,
}: {
  planId: string
  detail: MealPlanDetail | null
  stored: StoredDraft<MealPlanDef> | null
  recipes: RecipeOut[]
}) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [saved] = useState(() => (detail ? toPlanDef(detail) : null))
  const original = saved ?? EMPTY
  const [plan, setPlan] = useState(stored?.plan ?? original)
  const [base, setBase] = useState(stored ? stored.base : saved)
  const [day, setDay] = useState<Weekday>(() => weekdayOf(new Date()))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const draftId = `meal:${planId}`
  const dirty = !same(plan, original)
  const targets = plan.daily_targets

  function change(part: Partial<MealPlanDef>) {
    const next = { ...plan, ...part }
    setPlan(next)
    void saveDraft(draftId, { base, plan: next })
  }

  async function run(action: () => Promise<unknown>, leave = true) {
    setBusy(true)
    setError(null)
    try {
      await action()
      if (!leave) return
      await queryClient.invalidateQueries()
      navigate('/meals/plans')
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  async function save() {
    // Saving replaces the prep steps, so their ticks have to arrive first.
    if (!(await allSent())) return setError(NOT_SENT)
    const body = finalizePlan(plan)
    await run(async () => {
      unwrap(
        detail
          ? await api.PUT('/meal-plans/{meal_plan_id}', {
              params: { path: { meal_plan_id: detail.id } },
              body,
            })
          : await api.POST('/meal-plans', { body }),
      )
      await clearDraft(draftId)
    })
  }

  const path = { params: { path: { meal_plan_id: planId } } }
  return (
    <>
      {dirty && <p className="text-signal">Unsaved changes, kept on this device.</p>}
      {!same(base, saved) && (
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

      <SectionHeader label="Menu" />
      <DayPicker day={day} onPick={setDay} />
      <DayMeals key={day} day={day} plan={plan} recipes={recipes} onChange={change} />
      <DayPrep day={day} plan={plan} onChange={change} />

      <SectionHeader label="Daily targets" />
      <Toggle
        value={targets != null}
        onChange={(on) =>
          change({
            daily_targets: on ? { kcal: 2500, protein_g: 150, carbs_g: 280, fat_g: 80 } : null,
          })
        }
      >
        Compare with targets
      </Toggle>
      {targets &&
        (
          [
            ['kcal', 'Calories, kcal', 50],
            ['protein_g', 'Protein, g', 5],
            ['carbs_g', 'Carbs, g', 5],
            ['fat_g', 'Fat, g', 5],
          ] as const
        ).map(([key, label, step]) => (
          <NumberField
            key={key}
            label={label}
            max={10000}
            step={step}
            value={targets[key] ?? 0}
            onChange={(value) => change({ daily_targets: { ...targets, [key]: value } })}
          />
        ))}

      <TextField
        label="Notes, one per line"
        multiline
        rows={3}
        value={(plan.notes ?? []).join('\n')}
        onChange={(text) => change({ notes: text.split('\n') })}
      />

      {error && <Alert>{error}</Alert>}
      {dirty ? (
        <>
          <ConfirmButton
            question="Throw away every unsaved change to this plan?"
            confirm="Discard"
            onConfirm={() => {
              setPlan(original)
              setBase(saved)
              void clearDraft(draftId)
            }}
          >
            Discard changes
          </ConfirmButton>
          <p>The shopping list stays as it is until you rebuild it from the menu.</p>
          <PrimaryButton disabled={busy || !plan.name.trim()} onClick={() => void save()}>
            Save meal plan
          </PrimaryButton>
        </>
      ) : (
        detail && (
          <>
            <Button
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  const text = unwrap(
                    await api.GET('/meal-plans/{meal_plan_id}/export', {
                      ...path,
                      parseAs: 'text',
                    }),
                  )
                  download(`${detail.key}.meal-plan.json`, text as string)
                }, false)
              }
            >
              Export to a file
            </Button>
            {!detail.is_active && (
              <>
                <Button
                  disabled={busy}
                  onClick={() =>
                    void run(async () =>
                      unwrap(await api.POST('/meal-plans/{meal_plan_id}/activate', path)),
                    )
                  }
                >
                  Make this the active plan
                </Button>
                <ConfirmButton
                  disabled={busy}
                  question="Delete this meal plan and its shopping list? Recipes are kept."
                  confirm="Delete"
                  onConfirm={() =>
                    void run(async () => {
                      const { error: failed, response } = await api.DELETE(
                        '/meal-plans/{meal_plan_id}',
                        path,
                      )
                      if (!response.ok) unwrap({ error: failed ?? {}, response })
                      await clearDraft(draftId)
                    })
                  }
                >
                  Delete this meal plan
                </ConfirmButton>
              </>
            )}
          </>
        )
      )}
    </>
  )
}

type PartProps = {
  day: Weekday
  plan: MealPlanDef
  onChange: (part: Partial<MealPlanDef>) => void
}

function DayMeals({ day, plan, recipes, onChange }: PartProps & { recipes: RecipeOut[] }) {
  const [open, setOpen] = useState<number | null>(null)
  const days = plan.days ?? []
  const meals = days.find((d) => d.day === day)?.meals ?? []
  const byKey = new Map(recipes.map((r) => [r.key, r]))
  const setMeals = (next: Day['meals']) => {
    const all = Object.keys(WEEKDAYS).flatMap((key) => {
      const list = key === day ? next : (days.find((d) => d.day === key)?.meals ?? [])
      return list.length > 0 ? [{ day: key as Weekday, meals: list }] : []
    })
    onChange({ days: all })
  }
  const slots = [...new Set([...SLOTS, ...days.flatMap((d) => d.meals.map((m) => m.slot))])]
  const total = sumMacros(
    meals.flatMap((m) => {
      const recipe = byKey.get(m.recipe)
      return recipe ? [{ recipe, servings: m.servings ?? 1 }] : []
    }),
  )
  const others = days.filter((d) => d.day !== day)

  return (
    <>
      {meals.length > 0 && <MacroLine macros={total} />}
      {meals.map((meal, i) =>
        open === i ? (
          <section
            key={i}
            aria-label={meal.slot}
            className="flex flex-col gap-3 border-2 border-signal p-3"
          >
            <TextField
              label="Meal"
              value={meal.slot.replaceAll('_', ' ')}
              suggestions={slots.map((s) => s.replaceAll('_', ' '))}
              onChange={(slot) =>
                setMeals(replaceAt(meals, i, { ...meal, slot: slot.replaceAll(' ', '_') }))
              }
            />
            <SelectField
              label="Recipe"
              value={meal.recipe}
              options={[
                ...(byKey.has(meal.recipe)
                  ? []
                  : [{ value: meal.recipe, label: `${meal.recipe} (deleted)` }]),
                ...recipes.map((r) => ({ value: r.key, label: r.name })),
              ]}
              onChange={(recipe) => setMeals(replaceAt(meals, i, { ...meal, recipe }))}
            />
            <NumberField
              label="Servings"
              decimal
              min={0.5}
              max={20}
              step={0.5}
              value={meal.servings ?? 1}
              onChange={(servings) => setMeals(replaceAt(meals, i, { ...meal, servings }))}
            />
            <div className="flex gap-2">
              {([-1, 1] as const).map((by) => (
                <Button
                  key={by}
                  onClick={() => {
                    setMeals(moveBy(meals, i, by))
                    setOpen(Math.min(meals.length - 1, Math.max(0, i + by)))
                  }}
                >
                  {by < 0 ? 'Up' : 'Down'}
                </Button>
              ))}
              <Button
                onClick={() => {
                  setMeals(meals.filter((_, j) => j !== i))
                  setOpen(null)
                }}
              >
                Remove
              </Button>
            </div>
            <Button onClick={() => setOpen(null)}>Close</Button>
          </section>
        ) : (
          <ListRow
            key={i}
            status="pending"
            value={meal.slot.replaceAll('_', ' ')}
            onClick={() => setOpen(i)}
          >
            {byKey.get(meal.recipe)?.name ?? `${meal.recipe} (deleted)`}
          </ListRow>
        ),
      )}
      <Button
        disabled={recipes.length === 0}
        onClick={() => {
          const slot = SLOTS.find((s) => !meals.some((m) => m.slot === s)) ?? 'snack'
          setMeals([...meals, { slot, recipe: recipes[0]!.key, servings: 1 }])
          setOpen(meals.length)
        }}
      >
        + Add meal
      </Button>
      {recipes.length === 0 && <p>There are no recipes yet. Add some under Recipes first.</p>}
      {others.length > 0 && (
        <SelectField
          label="Copy a day here"
          value=""
          options={[
            { value: '', label: meals.length > 0 ? 'Replaces this day' : 'Pick a day' },
            ...others.map((d) => ({ value: d.day, label: WEEKDAYS[d.day]! })),
          ]}
          onChange={(from) => {
            const source = others.find((d) => d.day === from)
            if (source) setMeals(source.meals)
            setOpen(null)
          }}
        />
      )}
    </>
  )
}

function DayPrep({ day, plan, onChange }: PartProps) {
  const all = plan.prep_sessions ?? []
  return (
    <>
      {all.map((prep, i) => {
        if (prep.day !== day) return null
        const set = (part: Partial<typeof prep>) =>
          onChange({ prep_sessions: replaceAt(all, i, { ...prep, ...part }) })
        return (
          <section key={i} className="flex flex-col gap-3 border-2 border-fg p-3" aria-label="Prep">
            <TextField
              label="Prep"
              multiline
              value={prep.title}
              onChange={(title) => set({ title })}
            />
            <NumberField
              label="Minutes"
              max={1440}
              step={5}
              value={prep.minutes ?? 0}
              onChange={(minutes) => set({ minutes: minutes || null })}
            />
            <TextField
              label="Steps, one per line"
              multiline
              rows={6}
              value={prep.steps.join('\n')}
              onChange={(text) => set({ steps: text.split('\n') })}
            />
            <Button onClick={() => onChange({ prep_sessions: all.filter((_, j) => j !== i) })}>
              Remove prep
            </Button>
          </section>
        )
      })}
      <Button onClick={() => onChange({ prep_sessions: [...all, { day, title: '', steps: [] }] })}>
        + Add prep for {WEEKDAYS[day]}
      </Button>
    </>
  )
}
