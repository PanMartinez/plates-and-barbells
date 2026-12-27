import { openDB, type DBSchema, type IDBPDatabase } from 'idb'
import type { ExerciseBrief, MealsOut, PainEntry, TodayOut, WorkoutPlan } from '../api/client'
import type { ActiveSession } from '../workout/state'

export type OutboxOp = {
  /** Auto-incremented: the order writes were made, which is the order they are sent. */
  id?: number
  /** Writes with the same key replace each other while waiting, e.g. "set:<uuid>". */
  key: string
  method: 'PUT' | 'DELETE'
  path: string
  body?: unknown
  createdAt: string
  /** Bumped when a newer write replaces this one, so an in-flight send does not drop it. */
  version: number
  attempts: number
  lastError?: string
}

export type FailedOp = OutboxOp & { failedAt: string; status: number; response?: unknown }

interface PlatesDB extends DBSchema {
  outbox: { key: number; value: OutboxOp; indexes: { by_key: string } }
  failed: { key: number; value: FailedOp }
  plans: { key: string; value: { templateId: string; plan: WorkoutPlan; savedAt: string } }
  cache: { key: string; value: unknown }
  active: { key: string; value: ActiveSession }
}

export type { PlatesDB }

let dbPromise: Promise<IDBPDatabase<PlatesDB>> | null = null

export function getDb(): Promise<IDBPDatabase<PlatesDB>> {
  dbPromise ??= openDB<PlatesDB>('plates', 1, {
    upgrade(db) {
      const outbox = db.createObjectStore('outbox', { keyPath: 'id', autoIncrement: true })
      outbox.createIndex('by_key', 'key')
      db.createObjectStore('failed', { keyPath: 'id' })
      db.createObjectStore('plans', { keyPath: 'templateId' })
      db.createObjectStore('cache')
      db.createObjectStore('active')
    },
  })
  return dbPromise
}

/** Test helper: forget the open connection so a fresh fake database is used. */
export async function resetDbForTests(): Promise<void> {
  if (dbPromise) (await dbPromise).close()
  dbPromise = null
  indexedDB.deleteDatabase('plates')
}

export async function savePlan(plan: WorkoutPlan): Promise<void> {
  const db = await getDb()
  await db.put('plans', { templateId: plan.template.id, plan, savedAt: new Date().toISOString() })
}

export async function loadPlan(templateId: string): Promise<WorkoutPlan | undefined> {
  return (await (await getDb()).get('plans', templateId))?.plan
}

export async function saveToday(today: TodayOut): Promise<void> {
  await (await getDb()).put('cache', today, 'today')
}

export async function loadToday(): Promise<TodayOut | undefined> {
  return (await (await getDb()).get('cache', 'today')) as TodayOut | undefined
}

export async function saveMeals(meals: MealsOut): Promise<void> {
  await (await getDb()).put('cache', meals, 'meals')
}

export async function loadMeals(): Promise<MealsOut | undefined> {
  return (await (await getDb()).get('cache', 'meals')) as MealsOut | undefined
}

export async function savePains(pains: PainEntry[]): Promise<void> {
  await (await getDb()).put('cache', pains, 'pains')
}

export async function loadPains(): Promise<PainEntry[] | undefined> {
  return (await (await getDb()).get('cache', 'pains')) as PainEntry[] | undefined
}

/** An unfinished plan edit, kept so that leaving the editor or a reload loses nothing. */
export type StoredDraft<T> = { base: T | null; plan: T }

export async function saveDraft<T>(id: string, draft: StoredDraft<T>): Promise<void> {
  await (await getDb()).put('cache', draft, `draft:${id}`)
}

export async function loadDraft<T>(id: string): Promise<StoredDraft<T> | null> {
  return ((await (await getDb()).get('cache', `draft:${id}`)) as StoredDraft<T> | undefined) ?? null
}

export async function clearDraft(id: string): Promise<void> {
  await (await getDb()).delete('cache', `draft:${id}`)
}

export async function saveLibrary(exercises: ExerciseBrief[]): Promise<void> {
  await (await getDb()).put('cache', exercises, 'exercises')
}

export async function loadLibrary(): Promise<ExerciseBrief[]> {
  return ((await (await getDb()).get('cache', 'exercises')) as ExerciseBrief[] | undefined) ?? []
}
