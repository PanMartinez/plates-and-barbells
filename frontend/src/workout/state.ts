/**
 * The workout in progress, held on the device. Pure functions only: every change returns a new
 * session plus the writes to queue, so the logic is testable without React or a network.
 */
import type { ExerciseBrief, ItemPlan, LastPerformance, SetPut, WorkoutPlan } from '../api/client'

export type LocalSet = {
  id: string
  itemId: string
  exerciseId: string
  setNumber: number
  weight: number | null
  reps: number | null
  seconds: number | null
  /** 0-3, 4 means "4 or more", null means skipped. */
  rir: number | null
  performedAt: string
}

/** The same as in the plan package, for an item that does not say. */
export const DEFAULT_REST_SECONDS = 120

export type Rest = { startedAt: string; endsAt: string }

export type ActiveSession = {
  sessionId: string
  templateId: string
  startedAt: string
  plan: WorkoutPlan
  /** Item id -> the exercise swapped in for this session. */
  swaps: Record<string, ExerciseBrief>
  /** Item id -> last performance of the swapped-in exercise, when known. */
  swapLast: Record<string, LastPerformance | null>
  /** Item id -> sets added beyond the plan. */
  extraSets: Record<string, number>
  sets: LocalSet[]
  warmupDone: number[]
  rest: Rest | null
  /** The set whose RIR question is showing. */
  askRirFor: string | null
}

export type Draft = { weight: number | null; reps: number | null; seconds: number | null }

export type QueuedWrite = {
  key: string
  method: 'PUT' | 'DELETE'
  path: string
  body?: unknown
  coalesce?: boolean
}

export type Change = { session: ActiveSession; writes: QueuedWrite[] }

export const RIR_CHOICES = [0, 1, 2, 3, 4] as const

// --- Reading -----------------------------------------------------------------------------------

export function exerciseFor(session: ActiveSession, item: ItemPlan): ExerciseBrief {
  return session.swaps[item.item_id] ?? item.exercise
}

export function isSwapped(session: ActiveSession, item: ItemPlan): boolean {
  return item.item_id in session.swaps && session.swaps[item.item_id]!.id !== item.exercise.id
}

/** The target applies only to the exercise it was written for. */
export function targetFor(session: ActiveSession, item: ItemPlan): ItemPlan['target'] {
  const target = item.target
  return target && target.exercise_id === exerciseFor(session, item).id ? target : null
}

export function lastFor(session: ActiveSession, item: ItemPlan): LastPerformance | null {
  if (isSwapped(session, item)) return session.swapLast[item.item_id] ?? null
  return item.last_time ?? null
}

export function setsFor(session: ActiveSession, itemId: string): LocalSet[] {
  return session.sets.filter((s) => s.itemId === itemId).sort((a, b) => a.setNumber - b.setNumber)
}

export function rowCount(session: ActiveSession, item: ItemPlan): number {
  const target = targetFor(session, item)
  const planned = (target?.sets ?? item.sets) + (session.extraSets[item.item_id] ?? 0)
  const highest = Math.max(0, ...setsFor(session, item.item_id).map((s) => s.setNumber))
  return Math.max(planned, highest)
}

/** The next set to do, or undefined when every set of the exercise is logged. */
export function firstOpenSet(session: ActiveSession, item: ItemPlan): number | undefined {
  const logged = new Set(setsFor(session, item.item_id).map((s) => s.setNumber))
  return Array.from({ length: rowCount(session, item) }, (_, i) => i + 1).find(
    (n) => !logged.has(n),
  )
}

/**
 * The exercise to show open: the one with an unanswered question, then the one being done, then
 * the first with sets left. Null when all are done.
 */
export function currentItemId(session: ActiveSession): string | null {
  const asked = session.sets.find((s) => s.id === session.askRirFor)
  if (asked) return asked.itemId
  const items = session.plan.items
  const unfinished = items.filter((i) => firstOpenSet(session, i) !== undefined)
  const latest = [...session.sets].sort((a, b) => a.performedAt.localeCompare(b.performedAt)).at(-1)
  const started = unfinished.find((i) => i.item_id === latest?.itemId)
  return (started ?? unfinished[0])?.item_id ?? null
}

export function doneCount(session: ActiveSession): { done: number; planned: number } {
  const planned = session.plan.items.reduce((n, item) => n + rowCount(session, item), 0)
  return { done: session.sets.length, planned }
}

// --- Pre-filling a set row ---------------------------------------------------------------------

function clamp(value: number, low: number | null | undefined, high: number | null | undefined) {
  let out = value
  if (low != null) out = Math.max(out, low)
  if (high != null) out = Math.min(out, high)
  return out
}

/**
 * What a set row shows before it is confirmed.
 *
 * Weight: the previous set of this exercise today, else the target, else the same set last time
 * (or its last set), else nothing: the first session's entry becomes the baseline.
 * Reps: the target, else last time's reps for that set kept inside the rep range, else the
 * bottom of the range. Seconds work the same way as reps.
 */
export function prefill(
  item: ItemPlan,
  exercise: ExerciseBrief,
  target: ItemPlan['target'],
  last: LastPerformance | null,
  earlierToday: LocalSet[],
  setNumber: number,
): Draft {
  const previous = earlierToday.filter((s) => s.exerciseId === exercise.id).at(-1)
  const lastSets = last?.sets ?? []
  const lastSame = lastSets.find((s) => s.set_number === setNumber) ?? lastSets.at(-1)

  if (exercise.tracking === 'time') {
    const seconds = target?.seconds ?? lastSame?.seconds ?? item.seconds ?? 30
    return { weight: null, reps: null, seconds }
  }

  let weight: number | null = null
  if (exercise.tracking === 'weight_reps' || exercise.loadable) {
    weight = previous?.weight ?? target?.weight ?? lastSame?.weight ?? null
    if (weight === null && exercise.loadable) weight = 0
  }

  let reps: number
  if (target?.reps != null) reps = target.reps
  else if (lastSame?.reps != null) reps = clamp(lastSame.reps, item.rep_min, item.rep_max)
  else reps = item.rep_min ?? item.rep_max ?? 10
  return { weight, reps, seconds: null }
}

// --- Steppers ----------------------------------------------------------------------------------

const round2 = (value: number) => Math.round(value * 100) / 100

export function stepWeight(weight: number | null, increment: number, direction: 1 | -1): number {
  const step = increment > 0 ? increment : 1
  return Math.max(0, round2((weight ?? 0) + direction * step))
}

export function stepCount(value: number | null, step: number, direction: 1 | -1): number {
  return Math.max(0, (value ?? 0) + direction * step)
}

export function formatNumber(value: number | null | undefined): string {
  if (value == null) return '–'
  return Number.isInteger(value) ? String(value) : String(round2(value))
}

/** "40 × 10", "+5 × 8", "× 12", "30 s". */
export function describeSet(
  set: { weight?: number | null; reps?: number | null; seconds?: number | null },
  exercise: ExerciseBrief,
): string {
  if (set.seconds != null && set.reps == null) return `${set.seconds} s`
  const reps = set.reps ?? '–'
  if (exercise.tracking === 'bodyweight_reps') {
    return set.weight ? `+${formatNumber(set.weight)} × ${reps}` : `× ${reps}`
  }
  return `${formatNumber(set.weight)} × ${reps}`
}

/** "3 × 8 at 62.5 kg", "3 × 8 +5 kg", "3 × 12", "2 × 35 s". */
/** Several sets in one line: "80 kg: 8, 8, 7", or each set in full when the weight changed. */
export function describeSets(
  sets: Array<{ weight?: number | null; reps?: number | null; seconds?: number | null }>,
  exercise: ExerciseBrief,
  units: string,
): string {
  const weight = sets[0]?.weight ?? null
  if (sets.some((s) => (s.weight ?? null) !== weight)) {
    return sets.map((s) => describeSet(s, exercise)).join(', ')
  }
  const amounts = sets
    .map((s) => (s.seconds != null && s.reps == null ? `${s.seconds} s` : (s.reps ?? '–')))
    .join(', ')
  if (!weight) return amounts
  const sign = exercise.tracking === 'bodyweight_reps' ? '+' : ''
  return `${sign}${formatNumber(weight)} ${units}: ${amounts}`
}

export function describeTarget(
  target: { sets: number; weight?: number | null; reps?: number | null; seconds?: number | null },
  exercise: ExerciseBrief,
  units: string,
): string {
  if (target.seconds != null) return `${target.sets} × ${target.seconds} s`
  const amount = `${target.sets} × ${target.reps ?? '–'}`
  if (!target.weight) return amount
  const sign = exercise.tracking === 'bodyweight_reps' ? '+' : 'at '
  return `${amount} ${sign}${formatNumber(target.weight)} ${units}`
}

// --- Changes -----------------------------------------------------------------------------------

export function sessionPath(sessionId: string): string {
  return `/sessions/${sessionId}`
}

export function setPath(sessionId: string, setId: string): string {
  return `/sessions/${sessionId}/sets/${setId}`
}

export function toSetPut(set: LocalSet): SetPut {
  return {
    exercise_id: set.exerciseId,
    template_item_id: set.itemId,
    set_number: set.setNumber,
    set_type: 'working',
    weight: set.weight,
    reps: set.reps,
    seconds: set.seconds,
    rir: set.rir,
    performed_at: set.performedAt,
  }
}

function writeSet(session: ActiveSession, set: LocalSet): QueuedWrite {
  return {
    key: `set:${set.id}`,
    method: 'PUT',
    path: setPath(session.sessionId, set.id),
    body: toSetPut(set),
    coalesce: true,
  }
}

export function startSession(plan: WorkoutPlan, sessionId: string, now: Date): Change {
  const session: ActiveSession = {
    sessionId,
    templateId: plan.template.id,
    startedAt: now.toISOString(),
    plan,
    // Swaps the user accepted with the target. Plans cached by an older version have none.
    swaps: Object.fromEntries(
      plan.items.flatMap((i) => (i.swap ? [[i.item_id, i.swap.exercise]] : [])),
    ),
    swapLast: Object.fromEntries(
      plan.items.flatMap((i) => (i.swap ? [[i.item_id, i.swap.last_time ?? null]] : [])),
    ),
    extraSets: {},
    sets: [],
    warmupDone: [],
    rest: null,
    askRirFor: null,
  }
  return {
    session,
    writes: [
      {
        key: `session:${sessionId}`,
        method: 'PUT',
        path: sessionPath(sessionId),
        body: { template_id: plan.template.id, started_at: session.startedAt },
      },
    ],
  }
}

/** How long to rest after a set of this item. Plans cached by an older version do not say. */
export function restSeconds(item: Pick<ItemPlan, 'rest_seconds'>): number {
  return (item.rest_seconds as number | undefined) ?? DEFAULT_REST_SECONDS
}

/**
 * Confirm a set: add it, or update it if it was already logged. Starts the rest timer, for as long
 * as the plan says for this item.
 */
export function confirmSet(
  session: ActiveSession,
  item: ItemPlan,
  setNumber: number,
  draft: Draft,
  newId: string,
  now: Date,
): Change {
  const existing = setsFor(session, item.item_id).find((s) => s.setNumber === setNumber)
  const exercise = exerciseFor(session, item)
  const set: LocalSet = existing
    ? { ...existing, weight: draft.weight, reps: draft.reps, seconds: draft.seconds }
    : {
        id: newId,
        itemId: item.item_id,
        exerciseId: exercise.id,
        setNumber,
        weight: draft.weight,
        reps: draft.reps,
        seconds: draft.seconds,
        rir: null,
        performedAt: now.toISOString(),
      }
  const sets = existing
    ? session.sets.map((s) => (s.id === set.id ? set : s))
    : [...session.sets, set]
  const seconds = restSeconds(item)
  const rest = existing
    ? session.rest
    : seconds === 0
      ? null
      : {
          startedAt: now.toISOString(),
          endsAt: new Date(now.getTime() + seconds * 1000).toISOString(),
        }
  return {
    session: { ...session, sets, rest, askRirFor: set.id },
    writes: [writeSet(session, set)],
  }
}

/** Answer (or skip, with null) the reps-in-reserve question for a set. */
export function setRir(session: ActiveSession, setId: string, rir: number | null): Change {
  const set = session.sets.find((s) => s.id === setId)
  if (!set) return { session: { ...session, askRirFor: null }, writes: [] }
  const updated = { ...set, rir }
  return {
    session: {
      ...session,
      sets: session.sets.map((s) => (s.id === setId ? updated : s)),
      askRirFor: null,
    },
    writes: rir === set.rir ? [] : [writeSet(session, updated)],
  }
}

export function removeSet(session: ActiveSession, setId: string): Change {
  return {
    session: {
      ...session,
      sets: session.sets.filter((s) => s.id !== setId),
      askRirFor: session.askRirFor === setId ? null : session.askRirFor,
    },
    writes: [
      {
        key: `set:${setId}`,
        method: 'DELETE',
        path: setPath(session.sessionId, setId),
        coalesce: true,
      },
    ],
  }
}

export function addSet(session: ActiveSession, itemId: string): ActiveSession {
  return {
    ...session,
    extraSets: { ...session.extraSets, [itemId]: (session.extraSets[itemId] ?? 0) + 1 },
  }
}

export function swapExercise(
  session: ActiveSession,
  item: ItemPlan,
  exercise: ExerciseBrief,
  last: LastPerformance | null,
): ActiveSession {
  const swaps = { ...session.swaps }
  const swapLast = { ...session.swapLast }
  if (exercise.id === item.exercise.id) {
    delete swaps[item.item_id]
    delete swapLast[item.item_id]
  } else {
    swaps[item.item_id] = exercise
    swapLast[item.item_id] = last
  }
  return { ...session, swaps, swapLast }
}

export function toggleWarmup(session: ActiveSession, index: number): ActiveSession {
  const done = session.warmupDone.includes(index)
    ? session.warmupDone.filter((i) => i !== index)
    : [...session.warmupDone, index]
  return { ...session, warmupDone: done }
}

export function adjustRest(session: ActiveSession, seconds: number, now: Date): ActiveSession {
  if (!session.rest) return session
  const endsAt = Math.max(now.getTime(), new Date(session.rest.endsAt).getTime() + seconds * 1000)
  return { ...session, rest: { ...session.rest, endsAt: new Date(endsAt).toISOString() } }
}

export function stopRest(session: ActiveSession): ActiveSession {
  return { ...session, rest: null }
}

/** Finish or abandon. The session leaves the device once this write is queued. */
export function endSession(
  session: ActiveSession,
  status: 'completed' | 'abandoned',
  now: Date,
): QueuedWrite {
  return {
    key: `session:${session.sessionId}:end`,
    method: 'PUT',
    path: sessionPath(session.sessionId),
    body: {
      template_id: session.templateId,
      started_at: session.startedAt,
      ended_at: now.toISOString(),
      status,
    },
  }
}

export function restRemaining(rest: Rest | null, now: Date): number {
  if (!rest) return 0
  return Math.max(0, Math.ceil((new Date(rest.endsAt).getTime() - now.getTime()) / 1000))
}
