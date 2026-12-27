import { expect, it } from 'vitest'
import type { ExerciseOut } from '../api/client'
import { exercise } from '../workout/fixtures'
import {
  describePath,
  emptyPlan,
  finalize,
  moveBy,
  renumber,
  slugify,
  toDef,
  uniqueKey,
  usedExercises,
  withExercise,
  type Item,
  type Plan,
} from './draft'

const row: ExerciseOut = { ...exercise(), garmin_category: 'ROW' }
const plank: ExerciseOut = exercise({
  id: 'ex-plank',
  key: 'plank',
  name: 'Plank',
  tracking: 'time',
})
const curl: ExerciseOut = exercise({ id: 'ex-curl', key: 'curl', name: 'Curl' })
const slot: Item = {
  id: 'slot',
  exercise: 'row',
  sets: 3,
  reps: [8, 12],
  rest_seconds: 90,
  per_side: false,
}

const plan: Plan = {
  ...emptyPlan('2027-01-04'),
  name: 'Test',
  exercises: [{ ...toDef(row), name: 'Old name' }, toDef(curl)],
  workouts: [
    {
      id: 'a',
      name: 'Gym A',
      optional: false,
      items: [{ ...slot, alternatives: ['plank'], note: ' ' }],
    },
  ],
}

it('makes ids from names, Polish ones too', () => {
  expect(slugify('Wyciskanie leżąc – płaska ławka')).toBe('wyciskanie_lezac_plaska_lawka')
  expect(slugify('!!!')).toBe('plan')
  expect(uniqueKey('plan', ['plan', 'plan_2'])).toBe('plan_3')
})

it('sends only exercises in use, as they are in the library now', () => {
  const ready = finalize(plan, [row, plank, curl])
  expect(usedExercises(plan)).toEqual(['row', 'plank'])
  expect(ready.exercises.map((e) => e.name)).toEqual(['Chest-supported row', 'Plank'])
  expect(ready.exercises[0]!.garmin_category).toBe('ROW')
  expect(ready.workouts[0]!.items[0]!.note).toBeNull()
  // An exercise that left the library is still carried by the plan itself.
  expect(finalize(plan, [plank]).exercises[0]!.name).toBe('Old name')
})

it('changing the exercise keeps the slot and fits the prescription', () => {
  const timed = withExercise({ ...slot, alternatives: ['plank'] }, plank, 'plank')
  expect(timed).toMatchObject({
    id: 'slot',
    exercise: 'plank',
    reps: null,
    seconds: 30,
    alternatives: [],
  })
  expect(withExercise(timed, row, 'row')).toMatchObject({ reps: [8, 12], seconds: null })
})

it('reorders and renumbers', () => {
  expect(moveBy(['a', 'b', 'c'], 2, -1)).toEqual(['a', 'c', 'b'])
  expect(moveBy(['a', 'b'], 0, -1)).toEqual(['a', 'b'])
  const stage = { exercise: 'row', earliest_week: 1, optional: false }
  expect(
    renumber([
      { ...stage, stage: 3 },
      { ...stage, stage: 1 },
    ]).map((s) => s.stage),
  ).toEqual([1, 2])
})

it('says where a problem is in plain words', () => {
  expect(describePath(plan, 'workouts[0].items[0].reps')).toBe('Gym A, exercise 1, reps')
  expect(describePath(plan, 'rules.deload_weeks[1]')).toBe('rules, deload weeks 2')
  expect(describePath(null, 'workouts[3].name')).toBe('Workout 4, name')
})
