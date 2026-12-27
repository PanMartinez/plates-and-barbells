/** Small builders for tests. */
import type { ExerciseBrief, ItemPlan, WorkoutPlan } from '../api/client'

export function exercise(over: Partial<ExerciseBrief> = {}): ExerciseBrief {
  return {
    id: 'ex-row',
    key: 'row',
    name: 'Chest-supported row',
    muscle_group: 'back',
    equipment: 'machine',
    tracking: 'weight_reps',
    unilateral: false,
    increment: 2.5,
    loadable: false,
    note: null,
    ...over,
  }
}

export function item(over: Partial<ItemPlan> = {}): ItemPlan {
  return {
    item_id: 'item-row',
    key: 'row',
    position: 0,
    exercise: exercise(),
    ladder: null,
    planned_sets: 3,
    sets: 3,
    rep_min: 8,
    rep_max: 12,
    seconds: null,
    rest_seconds: 120,
    target_rir: 2,
    per_side: false,
    note: null,
    alternatives: [],
    target: null,
    last_time: null,
    ...over,
  }
}

export function plan(items: ItemPlan[] = [item()]): WorkoutPlan {
  return {
    template: {
      id: 'tpl-a',
      key: 'gym_a',
      name: 'Gym A: upper body',
      weekday: 'mon',
      optional: false,
    },
    program: {
      id: 'p',
      key: 'p',
      name: 'Plan',
      units: 'kg',
      week: 1,
      weeks: 19,
      is_deload: false,
      started: true,
    },
    warmup: [{ name: 'Band pull-aparts', prescription: '2 x 15' }],
    items,
    pain_hold: null,
    soreness_groups: [],
  }
}
