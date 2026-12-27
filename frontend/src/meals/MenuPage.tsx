import { useState } from 'react'
import { useNavigate } from 'react-router'
import type { MealPlanDetail } from '../api/client'
import { sentence } from '../lib/text'
import { WEEKDAYS } from '../lib/weekdays'
import { Alert, Button, HeroStat, ListRow, Panel, ProgressBar, SectionHeader } from '../ui/kit'
import { formatNumber } from '../workout/state'
import { amountText, mealsOf, sumMacros, weekdayOf, type Macros, type Weekday } from './meals'
import { DayPicker, MealsScreen } from './parts'
import { useMeals } from './store'

/** The day's recipes in the order they are eaten, and the day's prep. Opens on today. */
export default function MenuPage() {
  const navigate = useNavigate()
  const { query, plan, tickStep, clearPrep } = useMeals()
  const [day, setDay] = useState<Weekday>(() => weekdayOf(new Date()))
  const meals = plan ? mealsOf(plan, day) : []
  const prep = plan?.prep_sessions.filter((p) => p.day === day) ?? []

  return (
    <MealsScreen title="Meals">
      {query.isPending && <p>Loading…</p>}
      {query.isError && !plan && <Alert>Could not load your meals. Check the connection.</Alert>}
      {query.data && !plan && (
        <>
          <p>No active meal plan. Create or import one to get started.</p>
          <Button onClick={() => navigate('/meals/plans')}>Meal plans</Button>
        </>
      )}
      {plan && (
        <>
          <DayPicker day={day} onPick={setDay} />
          {meals.length > 0 ? (
            <DayTotals plan={plan} label={WEEKDAYS[day]!} total={sumMacros(meals)} />
          ) : (
            <p>Nothing on the menu for {WEEKDAYS[day]}.</p>
          )}

          {prep.map((p) => {
            const done = p.steps.filter((s) => s.done).length
            return (
              <section key={p.id} className="frame flex flex-col gap-2 px-4 pt-4 pb-5 text-long">
                <SectionHeader
                  label={`Prep${p.minutes ? `, ${p.minutes} min` : ''}`}
                  count={`${done} of ${p.steps.length}`}
                />
                <p>{p.title}</p>
                {p.steps.map((s) => (
                  <ListRow
                    key={s.id}
                    status={s.done ? 'done' : 'pending'}
                    onClick={() => tickStep(s.id, !s.done)}
                  >
                    {s.text}
                  </ListRow>
                ))}
                {done > 0 && <Button onClick={() => clearPrep(p.id)}>Clear ticks</Button>}
              </section>
            )
          })}

          {meals.map(({ slot, recipe, servings }, i) => (
            <details key={`${day}-${i}`} open className="frame px-4 pt-3 pb-5 text-long">
              <summary className="flex min-h-11 cursor-pointer flex-col justify-center">
                <span className="flex justify-between gap-2 text-label text-soft">
                  <span>{sentence(slot)}</span>
                  <span>{recipe.minutes > 0 && `${recipe.minutes} min`}</span>
                </span>
                <span className="text-heading font-semibold">
                  {recipe.name}
                  {servings !== 1 && ` × ${formatNumber(servings)}`}
                </span>
              </summary>
              <div className="flex flex-col gap-3 pt-2">
                <MacroLine macros={sumMacros([{ recipe, servings }])} />
                {recipe.ingredients.length > 0 && (
                  <ul>
                    {recipe.ingredients.map((ing, j) => (
                      <li
                        key={j}
                        className="flex justify-between gap-3 border-b border-raised py-1"
                      >
                        <span className="min-w-0">
                          {ing.name}
                          {ing.note && ` (${ing.note})`}
                        </span>
                        <span className="shrink-0">
                          {amountText(ing.amount * servings, ing.unit)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
                {recipe.steps.length > 0 && (
                  <ol className="flex flex-col gap-2">
                    {recipe.steps.map((step, j) => (
                      <li key={j} className="flex gap-2">
                        <span className="text-signal">{j + 1}.</span>
                        <span className="min-w-0">{step}</span>
                      </li>
                    ))}
                  </ol>
                )}
              </div>
            </details>
          ))}
          {plan.notes.map((note) => (
            <p key={note} className="text-long">
              {note}
            </p>
          ))}
        </>
      )}
    </MealsScreen>
  )
}

function DayTotals({ plan, label, total }: { plan: MealPlanDetail; label: string; total: Macros }) {
  const of = (value: number, target: number | null) =>
    target == null ? `${value} g` : `${value} of ${formatNumber(target)} g`
  return (
    <Panel label={label}>
      <HeroStat
        value={total.kcal}
        unit={plan.target_kcal == null ? 'kcal' : `of ${formatNumber(plan.target_kcal)} kcal`}
      />
      {plan.target_kcal != null && (
        <ProgressBar label="Calories" value={total.kcal} max={plan.target_kcal} />
      )}
      <dl className="grid grid-cols-3 gap-2 text-label">
        {(
          [
            ['Protein', total.protein_g, plan.target_protein_g],
            ['Carbs', total.carbs_g, plan.target_carbs_g],
            ['Fat', total.fat_g, plan.target_fat_g],
          ] as const
        ).map(([name, value, target]) => (
          <div key={name}>
            <dt className="text-soft">{name}</dt>
            <dd>{of(value, target)}</dd>
          </div>
        ))}
      </dl>
    </Panel>
  )
}

export function MacroLine({ macros }: { macros: Macros }) {
  return (
    <p className="text-label text-soft">
      {macros.kcal} kcal, protein {macros.protein_g} g, carbs {macros.carbs_g} g, fat {macros.fat_g}{' '}
      g
    </p>
  )
}
