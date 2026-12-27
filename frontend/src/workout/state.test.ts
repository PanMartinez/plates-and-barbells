import { describe, expect, it } from 'vitest'
import type { ExerciseBrief, ItemPlan, LastPerformance, WorkoutPlan } from '../api/client'
import {
  addSet,
  adjustRest,
  confirmSet,
  currentItemId,
  describeSet,
  describeSets,
  doneCount,
  endSession,
  exerciseFor,
  lastFor,
  prefill,
  removeSet,
  restRemaining,
  rowCount,
  setRir,
  startSession,
  stepCount,
  stepWeight,
  swapExercise,
  targetFor,
  toggleWarmup,
  type ActiveSession,
  type LocalSet,
} from './state'

const NOW = new Date('2027-01-04T17:00:00Z')

function exercise(over: Partial<ExerciseBrief> = {}): ExerciseBrief {
  return {
    id: 'ex-row',
    key: 'row',
    name: 'Row',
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

function last(sets: Array<[number | null, number | null]>, exerciseId = 'ex-row'): LastPerformance {
  return {
    session_id: 'old',
    date: '2026-12-28',
    exercise_id: exerciseId,
    sets: sets.map(([weight, reps], i) => ({
      id: `old-${i}`,
      session_id: 'old',
      template_item_id: 'item-row',
      exercise_id: exerciseId,
      set_number: i + 1,
      set_type: 'working',
      weight,
      reps,
      seconds: null,
      rir: 2,
      performed_at: '2026-12-28T17:00:00Z',
    })),
  }
}

function item(over: Partial<ItemPlan> = {}): ItemPlan {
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

function plan(items: ItemPlan[]): WorkoutPlan {
  return {
    template: { id: 'tpl-a', key: 'gym_a', name: 'Gym A', weekday: 'mon', optional: false },
    program: {
      id: 'p',
      key: 'p',
      name: 'P',
      units: 'kg',
      week: 1,
      weeks: 19,
      is_deload: false,
      started: true,
    },
    warmup: [{ name: 'Band pull-aparts', prescription: '2 x 15' }],
    items,
  }
}

function target(over: Partial<NonNullable<ItemPlan['target']>> = {}): ItemPlan['target'] {
  return {
    id: 't',
    exercise_id: 'ex-row',
    weight: 42.5,
    sets: 3,
    reps: 9,
    seconds: null,
    status: 'proposed',
    source: 'rules',
    reason: 'One more rep',
    ...over,
  }
}

function session(items: ItemPlan[]): ActiveSession {
  return startSession(plan(items), 'sess-1', NOW).session
}

describe('prefill', () => {
  it('first session ever: no weight, bottom of the rep range', () => {
    expect(prefill(item(), exercise(), null, null, [], 1)).toEqual({
      weight: null,
      reps: 8,
      seconds: null,
    })
  })

  it('uses the target when there is one', () => {
    expect(prefill(item(), exercise(), target(), last([[40, 12]]), [], 1)).toEqual({
      weight: 42.5,
      reps: 9,
      seconds: null,
    })
  })

  it('without a target, repeats last time for the same set, kept inside the range', () => {
    const history = last([
      [40, 13],
      [40, 7],
    ])
    expect(prefill(item(), exercise(), null, history, [], 1).reps).toBe(12)
    expect(prefill(item(), exercise(), null, history, [], 2)).toEqual({
      weight: 40,
      reps: 8,
      seconds: null,
    })
    expect(prefill(item(), exercise(), null, history, [], 3).weight).toBe(40) // falls back
  })

  it('later sets follow the weight actually used today', () => {
    const today: LocalSet[] = [
      {
        id: 's1',
        itemId: 'item-row',
        exerciseId: 'ex-row',
        setNumber: 1,
        weight: 45,
        reps: 9,
        seconds: null,
        rir: 2,
        performedAt: NOW.toISOString(),
      },
    ]
    expect(prefill(item(), exercise(), target(), null, today, 2).weight).toBe(45)
    expect(prefill(item(), exercise(), target(), null, today, 2).reps).toBe(9)
  })

  it('bodyweight exercises have no weight; loadable ones start at +0', () => {
    const pushUp = exercise({ tracking: 'bodyweight_reps', increment: 0 })
    expect(prefill(item(), pushUp, null, null, [], 1).weight).toBeNull()
    const loadable = exercise({ tracking: 'bodyweight_reps', loadable: true, increment: 2.5 })
    expect(prefill(item(), loadable, null, null, [], 1).weight).toBe(0)
  })

  it('timed holds prefill seconds from the target, last time, then the plan', () => {
    const plank = exercise({ tracking: 'time', increment: 0 })
    const timed = item({ rep_min: null, rep_max: null, seconds: 30 })
    expect(prefill(timed, plank, null, null, [], 1)).toEqual({
      weight: null,
      reps: null,
      seconds: 30,
    })
    expect(prefill(timed, plank, target({ seconds: 35, reps: null }), null, [], 1).seconds).toBe(35)
  })
})

describe('steppers and formatting', () => {
  it('steps weight by the increment without going below zero', () => {
    expect(stepWeight(40, 2.5, 1)).toBe(42.5)
    expect(stepWeight(1.25, 2.5, -1)).toBe(0)
    expect(stepWeight(null, 2, 1)).toBe(2)
    expect(stepWeight(0.1 + 0.2, 1.25, 1)).toBe(1.55) // no floating-point noise
    expect(stepWeight(10, 0, 1)).toBe(11) // an exercise with no increment steps by 1
  })

  it('steps reps and seconds', () => {
    expect(stepCount(8, 1, 1)).toBe(9)
    expect(stepCount(0, 1, -1)).toBe(0)
    expect(stepCount(30, 5, 1)).toBe(35)
  })

  it('describes sets', () => {
    expect(describeSet({ weight: 42.5, reps: 9 }, exercise())).toBe('42.5 × 9')
    const bw = exercise({ tracking: 'bodyweight_reps' })
    expect(describeSet({ weight: null, reps: 12 }, bw)).toBe('× 12')
    expect(describeSet({ weight: 5, reps: 8 }, bw)).toBe('+5 × 8')
    expect(describeSet({ seconds: 30, reps: null }, exercise({ tracking: 'time' }))).toBe('30 s')
  })
})

it('describes several sets in one line', () => {
  const set = (weight: number | null, reps: number) => ({ weight, reps })
  expect(describeSets([set(80, 8), set(80, 7)], exercise(), 'kg')).toBe('80 kg: 8, 7')
  expect(describeSets([set(80, 8), set(75, 8)], exercise(), 'kg')).toBe('80 × 8, 75 × 8')
  const push = exercise({ tracking: 'bodyweight_reps', loadable: true })
  expect(describeSets([set(0, 11), set(0, 10)], push, 'kg')).toBe('11, 10')
  expect(describeSets([set(5, 11)], push, 'kg')).toBe('+5 kg: 11')
  const plank = exercise({ tracking: 'time' })
  expect(describeSets([{ seconds: 30 }, { seconds: 35 }], plank, 'kg')).toBe('30 s, 35 s')
})

describe('the exercise shown open', () => {
  const items = ['a', 'b'].map((id) => item({ item_id: id, sets: 1, planned_sets: 1 }))
  const log = (session: ActiveSession, index: number) =>
    confirmSet(session, items[index]!, 1, { weight: 40, reps: 8, seconds: null }, `s-${index}`, NOW)
      .session

  it('stays until the question is answered, then moves to the next unfinished one', () => {
    let session = startSession(plan(items), 'x', NOW).session
    expect(currentItemId(session)).toBe('a')
    session = log(session, 0)
    expect(currentItemId(session)).toBe('a')
    session = setRir(session, 's-0', 2).session
    expect(currentItemId(session)).toBe('b')
    session = setRir(log(session, 1), 's-1', null).session
    expect(currentItemId(session)).toBeNull()
  })

  it('keeps to an exercise started out of order', () => {
    let session = startSession(plan(items), 'x', NOW).session
    session = addSet(setRir(log(session, 1), 's-1', 2).session, 'b')
    expect(currentItemId(session)).toBe('b')
  })
})

describe('session changes', () => {
  it('starting queues the session write', () => {
    const { session: s, writes } = startSession(plan([item()]), 'sess-1', NOW)
    expect(s.sets).toEqual([])
    expect(writes).toEqual([
      {
        key: 'session:sess-1',
        method: 'PUT',
        path: '/sessions/sess-1',
        body: { template_id: 'tpl-a', started_at: NOW.toISOString() },
      },
    ])
  })

  it('confirming a set logs it, asks for RIR and starts the rest timer', () => {
    const { session: s, writes } = confirmSet(
      session([item()]),
      item(),
      1,
      { weight: 40, reps: 10, seconds: null },
      'set-1',
      NOW,
    )
    expect(s.sets).toHaveLength(1)
    expect(s.askRirFor).toBe('set-1')
    expect(restRemaining(s.rest, NOW)).toBe(120)
    expect(writes[0]).toMatchObject({
      key: 'set:set-1',
      method: 'PUT',
      coalesce: true,
      path: '/sessions/sess-1/sets/set-1',
    })
    expect(writes[0]!.body).toMatchObject({
      weight: 40,
      reps: 10,
      rir: null,
      set_number: 1,
      template_item_id: 'item-row',
      exercise_id: 'ex-row',
      set_type: 'working',
    })
  })

  it('answering or skipping RIR updates the same set', () => {
    const logged = confirmSet(
      session([item()]),
      item(),
      1,
      { weight: 40, reps: 10, seconds: null },
      'set-1',
      NOW,
    ).session
    const answered = setRir(logged, 'set-1', 4)
    expect(answered.session.sets[0]!.rir).toBe(4)
    expect(answered.session.askRirFor).toBeNull()
    expect(answered.writes[0]!.key).toBe('set:set-1')
    const skipped = setRir(logged, 'set-1', null)
    expect(skipped.writes).toEqual([]) // nothing changed, nothing to send
    expect(skipped.session.askRirFor).toBeNull()
  })

  it('editing a logged set keeps its id and time and does not restart the timer', () => {
    const first = confirmSet(
      session([item()]),
      item(),
      1,
      { weight: 40, reps: 10, seconds: null },
      'set-1',
      NOW,
    ).session
    const later = new Date(NOW.getTime() + 60_000)
    const edited = confirmSet(
      { ...first, rest: null },
      item(),
      1,
      { weight: 40, reps: 11, seconds: null },
      'unused',
      later,
    )
    expect(edited.session.sets).toEqual([{ ...first.sets[0], reps: 11 }])
    expect(edited.session.rest).toBeNull()
  })

  it('removing a set queues a delete for it', () => {
    const logged = confirmSet(
      session([item()]),
      item(),
      1,
      { weight: 40, reps: 10, seconds: null },
      'set-1',
      NOW,
    ).session
    const { session: s, writes } = removeSet(logged, 'set-1')
    expect(s.sets).toEqual([])
    expect(writes[0]).toMatchObject({ key: 'set:set-1', method: 'DELETE', coalesce: true })
  })

  it('rows follow the target, extra sets, and sets already logged', () => {
    const it1 = item({ target: target({ sets: 2 }) })
    let s = session([it1])
    expect(rowCount(s, it1)).toBe(2)
    s = addSet(s, it1.item_id)
    expect(rowCount(s, it1)).toBe(3)
    expect(doneCount(s)).toEqual({ done: 0, planned: 3 })
  })

  it('a swap changes the exercise, drops the target and uses its own history', () => {
    const alt = exercise({ id: 'ex-cable', key: 'cable_row', name: 'Cable row' })
    const it1 = item({ target: target(), last_time: last([[40, 10]]), alternatives: [alt] })
    let s = session([it1])
    s = swapExercise(s, it1, alt, last([[30, 12]], 'ex-cable'))
    expect(exerciseFor(s, it1).id).toBe('ex-cable')
    expect(targetFor(s, it1)).toBeNull()
    expect(lastFor(s, it1)!.sets[0]!.weight).toBe(30)
    const logged = confirmSet(s, it1, 1, { weight: 30, reps: 12, seconds: null }, 'x', NOW)
    expect(logged.writes[0]!.body).toMatchObject({
      exercise_id: 'ex-cable',
      template_item_id: 'item-row',
    })
    // Swapping back restores the target.
    s = swapExercise(s, it1, it1.exercise, null)
    expect(targetFor(s, it1)).not.toBeNull()
  })

  it('warm-up ticks toggle', () => {
    let s = toggleWarmup(session([item()]), 0)
    expect(s.warmupDone).toEqual([0])
    s = toggleWarmup(s, 0)
    expect(s.warmupDone).toEqual([])
  })

  it('rests for as long as the plan says for the exercise', () => {
    const rest = (over: Partial<ItemPlan>) => {
      const it1 = item(over)
      const draft = { weight: 40, reps: 10, seconds: null }
      return confirmSet(session([it1]), it1, 1, draft, 'set-1', NOW).session.rest
    }
    expect(restRemaining(rest({ rest_seconds: 180 }), NOW)).toBe(180)
    expect(rest({ rest_seconds: 0 })).toBeNull()
    // A plan saved on the phone by an older version of the app.
    const old = { rest_seconds: undefined } as unknown as Partial<ItemPlan>
    expect(restRemaining(rest(old), NOW)).toBe(120)
  })

  it('rest can be lengthened or shortened, never into the past', () => {
    const s = confirmSet(
      session([item()]),
      item({ rest_seconds: 60 }),
      1,
      { weight: 40, reps: 10, seconds: null },
      'set-1',
      NOW,
    ).session
    expect(restRemaining(adjustRest(s, 15, NOW).rest, NOW)).toBe(75)
    expect(restRemaining(adjustRest(s, -90, NOW).rest, NOW)).toBe(0)
    const later = new Date(NOW.getTime() + 45_500)
    expect(restRemaining(s.rest, later)).toBe(15) // rounds up: never shows 0 early
  })

  it('finishing queues a completed session write with the end time', () => {
    const end = new Date(NOW.getTime() + 3_600_000)
    expect(endSession(session([item()]), 'completed', end)).toEqual({
      key: 'session:sess-1:end',
      method: 'PUT',
      path: '/sessions/sess-1',
      body: {
        template_id: 'tpl-a',
        started_at: NOW.toISOString(),
        ended_at: end.toISOString(),
        status: 'completed',
      },
    })
  })
})

it('starts with the exercise of an accepted swap, and ignores an open suggestion', () => {
  const press = exercise({ id: 'press', name: 'Machine press' })
  const base = item()
  const target = {
    id: 't1',
    exercise_id: 'press',
    weight: 40,
    sets: 3,
    reps: 8,
    seconds: null,
    status: 'accepted' as const,
    source: 'ai' as const,
    reason: 'A change of grip.',
  }
  const swapped = { ...base, target, swap: { exercise: press, last_time: null } }
  const session = startSession(plan([swapped]), 'sess-1', NOW).session
  expect(exerciseFor(session, swapped).id).toBe('press')
  expect(targetFor(session, swapped)?.weight).toBe(40)

  const suggestion = { ...target, status: 'proposed' as const, exercise: press, is_swap: true }
  const open = { ...base, suggestion }
  const other = startSession(plan([open]), 'sess-2', NOW).session
  expect(exerciseFor(other, open).id).toBe(base.exercise.id)
  expect(targetFor(other, open)).toBeNull()
})
