import { expect, it } from 'vitest'
import { mealPlan, oats, shoppingItem } from './fixtures'
import {
  amountText,
  bySection,
  finalizePlan,
  finalizeRecipe,
  mealsOf,
  menuNeeds,
  sumMacros,
  toPlanDef,
  toRecipeDef,
  weekdayOf,
} from './meals'

it('knows the weekday', () => {
  expect(weekdayOf(new Date(2027, 0, 4, 12))).toBe('mon')
  expect(weekdayOf(new Date(2027, 0, 10, 12))).toBe('sun')
})

it('adds up a day by servings', () => {
  expect(sumMacros(mealsOf(mealPlan(), 'mon'))).toEqual({
    kcal: 1380,
    protein_g: 92,
    carbs_g: 166,
    fat_g: 36,
  })
  expect(mealsOf(mealPlan(), 'wed')).toEqual([])
})

it('says what the menu needs only when the list falls short or counts otherwise', () => {
  const g = (amount: number) => [{ amount, unit: 'g' }]
  const needs = (part: Parameters<typeof shoppingItem>[0]) => menuNeeds(shoppingItem(part))
  expect(needs({ needed: g(2100) })).toEqual([])
  expect(needs({ needed: g(2400) })).toEqual([{ amount: 2400, unit: 'g', short: true }])
  expect(needs({ amount: 1, unit: 'jar', needed: g(140) })).toEqual([
    { amount: 140, unit: 'g', short: false },
  ])
})

it('groups by section in list order and formats amounts', () => {
  const items = ['Dairy', 'Dry', 'Dairy'].map((section, i) =>
    shoppingItem({ id: String(i), section }),
  )
  expect(bySection(items).map(([s, rows]) => [s, rows.length])).toEqual([
    ['Dairy', 2],
    ['Dry', 1],
  ])
  expect([amountText(1.5, 'pc'), amountText(null, null), amountText(2, null)]).toEqual([
    '1.5 pc',
    '',
    '2',
  ])
})

it('turns a plan into its editable form and drops blanks on saving', () => {
  const def = toPlanDef(mealPlan())
  expect(def.days).toEqual([
    { day: 'mon', meals: [{ slot: 'breakfast', recipe: 'oats', servings: 2 }] },
    { day: 'tue', meals: [{ slot: 'breakfast', recipe: 'oats', servings: 1 }] },
  ])
  const ready = finalizePlan({
    ...def,
    description: ' ',
    days: [
      { day: 'mon', meals: [{ slot: 'Second_Breakfast ', recipe: 'oats', servings: 1 }] },
      { day: 'sun', meals: [] },
    ],
    prep_sessions: [{ day: 'sun', title: 'Cook', steps: ['Boil.', '', ' '] }],
    notes: [''],
  })
  expect(ready.description).toBeNull()
  expect(ready.days).toHaveLength(1)
  expect(ready.days![0]!.meals[0]!.slot).toBe('second_breakfast')
  expect(ready.prep_sessions![0]!.steps).toEqual(['Boil.'])
  expect(ready.notes).toEqual([])

  const recipe = toRecipeDef(oats)
  const blank = { ...recipe.ingredients![0]!, name: ' ' }
  const saved = finalizeRecipe({ ...recipe, ingredients: [...recipe.ingredients!, blank] })
  expect(saved.ingredients).toHaveLength(1)
})
