/** Working on a plan package: pure functions, so the editors stay simple. */
import type { ExerciseOut, Schemas } from '../api/client'

export type Plan = Schemas['TrainingPlanPackage']
export type Workout = Plan['workouts'][number]
export type Item = Workout['items'][number]
export type Ladder = NonNullable<Plan['ladders']>[number]
export type Stage = Ladder['stages'][number]
export type Rules = NonNullable<Plan['rules']>
export type ExerciseDef = Plan['exercises'][number]

export function slugify(text: string, fallback = 'plan'): string {
  const slug = text
    .toLowerCase()
    .replaceAll('ł', 'l')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '_')
    .slice(0, 58)
    .replace(/^_+|_+$/g, '')
  return slug || fallback
}

export function uniqueKey(base: string, taken: Iterable<string>): string {
  const used = new Set(taken)
  let key = base
  for (let n = 2; used.has(key); n++) key = `${base}_${n}`
  return key
}

export function emptyPlan(startDate: string): Plan {
  return {
    format: 'training-plan',
    version: 2,
    id: 'new_plan',
    name: '',
    start_date: startDate,
    weeks: 12,
    units: 'kg',
    rules: {
      target_rir: 2,
      progression: 'double',
      deload_weeks: [],
      deload_set_reduction: 1,
      set_overrides: [],
      regression_pct: 7.5,
      regression_after_sessions: 2,
      seconds_increment: 5,
      avoid: [],
    },
    warmup: [],
    exercises: [],
    ladders: [],
    workouts: [],
  }
}

export function replaceAt<T>(list: T[], index: number, value: T): T[] {
  return list.map((entry, i) => (i === index ? value : entry))
}

export function moveBy<T>(list: T[], index: number, by: number): T[] {
  const to = index + by
  if (to < 0 || to >= list.length) return list
  const out = [...list]
  out.splice(to, 0, ...out.splice(index, 1))
  return out
}

export const renumber = (stages: Stage[]): Stage[] =>
  stages.map((stage, i) => ({ ...stage, stage: i + 1 }))

/** Give a slot another exercise, and a prescription that fits how it is measured. */
export function withExercise(item: Item, exercise: ExerciseDef | ExerciseOut, key: string): Item {
  const timed = exercise.tracking === 'time'
  return {
    ...item,
    exercise: key,
    ladder: null,
    reps: timed ? null : (item.reps ?? [8, 12]),
    seconds: timed ? (item.seconds ?? 30) : null,
    per_side: exercise.unilateral ?? false,
    alternatives: (item.alternatives ?? []).filter((a) => a !== key),
  }
}

export function toDef(e: ExerciseOut): ExerciseDef {
  return {
    id: e.key,
    name: e.name,
    muscle_group: e.muscle_group,
    equipment: e.equipment,
    tracking: e.tracking,
    unilateral: e.unilateral,
    increment: e.increment,
    loadable: e.loadable,
    note: e.note ?? null,
    garmin_category: e.garmin_category ?? null,
    garmin_name: e.garmin_name ?? null,
  }
}

export function usedExercises(plan: Plan): string[] {
  const keys = [
    ...(plan.ladders ?? []).flatMap((l) => l.stages.map((s) => s.exercise)),
    ...plan.workouts.flatMap((w) =>
      w.items.flatMap((i) => [...(i.exercise ? [i.exercise] : []), ...(i.alternatives ?? [])]),
    ),
    ...(plan.rules?.set_overrides ?? []).flatMap((o) => o.exercises ?? []),
  ]
  return [...new Set(keys)]
}

const orNull = (text: string | null | undefined) => text?.trim() || null

/**
 * The package to send: exactly the exercises the plan uses, as they are in the library now (so
 * an old draft never undoes an exercise edit), and empty optional texts left out.
 */
export function finalize(plan: Plan, library: ExerciseOut[]): Plan {
  const current = new Map(library.map((e) => [e.key, toDef(e)]))
  const own = new Map(plan.exercises.map((e) => [e.id, e]))
  return {
    ...plan,
    description: orNull(plan.description),
    warmup: (plan.warmup ?? [])
      .filter((w) => w.name.trim())
      .map((w) => ({ ...w, prescription: orNull(w.prescription) })),
    exercises: usedExercises(plan).flatMap((key) => current.get(key) ?? own.get(key) ?? []),
    ladders: (plan.ladders ?? []).map((l) => ({
      ...l,
      note: orNull(l.note),
      stages: l.stages.map((s) => ({ ...s, note: orNull(s.note) })),
    })),
    workouts: plan.workouts.map((w) => ({
      ...w,
      items: w.items.map((i) => ({ ...i, note: orNull(i.note) })),
    })),
  }
}

/** "workouts[0].items[2].reps" -> "Gym A, exercise 3, reps". */
export function describePath(raw: unknown, path: string): string {
  const plan = raw as (Partial<Plan> & { recipes?: Array<{ name?: string }> }) | null
  return path
    .replace(/^workouts\[(\d+)\]/, (_, i) => plan?.workouts?.[+i]?.name || `Workout ${+i + 1}`)
    .replace(/^ladders\[(\d+)\]/, (_, i) => plan?.ladders?.[+i]?.name || `Ladder ${+i + 1}`)
    .replace(/^exercises\[(\d+)\]/, (_, i) => plan?.exercises?.[+i]?.name || `Exercise ${+i + 1}`)
    .replace(/^recipes\[(\d+)\]/, (_, i) => plan?.recipes?.[+i]?.name || `Recipe ${+i + 1}`)
    .replace(/items\[(\d+)\]/, (_, i) => `exercise ${+i + 1}`)
    .replace(/\[(\d+)\]/g, (_, i) => ` ${+i + 1}`)
    .replaceAll('.', ', ')
    .replaceAll('_', ' ')
}

export function prescription(item: Item): string {
  const amount = item.seconds
    ? `${item.seconds} s`
    : item.reps
      ? item.reps[0] === item.reps[1]
        ? `${item.reps[0]}`
        : `${item.reps[0]}–${item.reps[1]}`
      : '–'
  return `${item.sets} × ${amount}`
}
