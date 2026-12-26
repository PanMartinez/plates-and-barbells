/** Working with the active meal plan: pure functions. */
import type { MealPlanDetail, RecipeOut, Schemas, ShoppingItemOut } from '../api/client'
import { slugify } from '../plans/draft'
import { formatNumber } from '../workout/state'

export type MealPlanDef = Schemas['MealPlanDef']
export type Day = MealPlanDef['days'] extends Array<infer D> | undefined ? D : never
export type Weekday = Day['day']
export type RecipeDef = Schemas['RecipeDef']
export type Macros = { kcal: number; protein_g: number; carbs_g: number; fat_g: number }

const BY_INDEX: Weekday[] = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat']
export const weekdayOf = (date: Date): Weekday => BY_INDEX[date.getDay()]!

/** Names that differ only in case or spacing are the same item, as on the server. */
export const sameName = (a: string | null | undefined, b: string | null | undefined) =>
  clean(a) === clean(b)
const clean = (text: string | null | undefined) =>
  (text ?? '').trim().replace(/\s+/g, ' ').toLowerCase()

export function amountText(amount: number | null | undefined, unit?: string | null): string {
  return [amount == null ? '' : formatNumber(amount), unit ?? ''].filter(Boolean).join(' ')
}

export function sumMacros(meals: Array<{ recipe: Macros; servings: number }>): Macros {
  const total = (key: keyof Macros) =>
    Math.round(meals.reduce((sum, m) => sum + m.recipe[key] * m.servings, 0))
  return {
    kcal: total('kcal'),
    protein_g: total('protein_g'),
    carbs_g: total('carbs_g'),
    fat_g: total('fat_g'),
  }
}

export function mealsOf(plan: MealPlanDetail, day: Weekday) {
  const recipes = new Map(plan.recipes.map((r) => [r.id, r]))
  return plan.menu
    .filter((m) => m.day === day)
    .map((m) => ({ ...m, recipe: recipes.get(m.recipe_id)! }))
}

/** Items by store section, sections in the order they first appear. */
export function bySection(items: ShoppingItemOut[]): Array<[string, ShoppingItemOut[]]> {
  const sections = new Map<string, ShoppingItemOut[]>()
  for (const item of items)
    sections.set(item.section, [...(sections.get(item.section) ?? []), item])
  return [...sections]
}

/**
 * What to say about an item: how much the menu uses when the list falls short, or when it is
 * counted in another unit (140 g from 1 jar), which only the user can judge.
 */
export function menuNeeds(item: ShoppingItemOut) {
  return (item.needed ?? []).flatMap((need) => {
    const short = sameName(need.unit, item.unit) && need.amount > (item.amount ?? 0)
    return short || !sameName(need.unit, item.unit) ? [{ ...need, short }] : []
  })
}

export function toPlanDef(plan: MealPlanDetail): MealPlanDef {
  const keys = new Map(plan.recipes.map((r) => [r.id, r.key]))
  const days: Day[] = []
  for (const meal of plan.menu) {
    let day = days.find((d) => d.day === meal.day)
    if (!day) days.push((day = { day: meal.day, meals: [] }))
    day.meals.push({ slot: meal.slot, recipe: keys.get(meal.recipe_id)!, servings: meal.servings })
  }
  const targets = {
    kcal: plan.target_kcal,
    protein_g: plan.target_protein_g,
    carbs_g: plan.target_carbs_g,
    fat_g: plan.target_fat_g,
  }
  return {
    name: plan.name,
    description: plan.description,
    daily_targets: Object.values(targets).some((v) => v != null) ? targets : null,
    days,
    prep_sessions: plan.prep_sessions.map((p) => ({
      day: p.day,
      title: p.title,
      minutes: p.minutes,
      steps: p.steps.map((s) => s.text),
    })),
    notes: plan.notes,
  }
}

const filled = (lines: string[] | undefined) =>
  (lines ?? []).map((l) => l.trim()).filter((l) => l !== '')

/** The draft without the blanks left by typing. */
export function finalizePlan(def: MealPlanDef): MealPlanDef {
  return {
    ...def,
    name: def.name.trim(),
    description: def.description?.trim() || null,
    days: (def.days ?? [])
      .filter((d) => d.meals.length > 0)
      .map((d) => ({ ...d, meals: d.meals.map((m) => ({ ...m, slot: slugify(m.slot, 'meal') })) })),
    prep_sessions: (def.prep_sessions ?? []).map((p) => ({ ...p, steps: filled(p.steps) })),
    notes: filled(def.notes),
  }
}

export function toRecipeDef(r: RecipeOut): RecipeDef {
  return {
    id: r.key,
    name: r.name,
    minutes: r.minutes,
    servings: r.servings,
    nutrition: { kcal: r.kcal, protein_g: r.protein_g, carbs_g: r.carbs_g, fat_g: r.fat_g },
    ingredients: r.ingredients,
    steps: r.steps,
  }
}

export function finalizeRecipe(def: RecipeDef): RecipeDef {
  return {
    ...def,
    name: def.name.trim(),
    ingredients: (def.ingredients ?? [])
      .filter((i) => i.name.trim())
      .map((i) => ({
        ...i,
        unit: i.unit.trim() || 'pc',
        note: i.note?.trim() || null,
        shopping_item: i.shopping_item?.trim() || null,
      })),
    steps: filled(def.steps),
  }
}
