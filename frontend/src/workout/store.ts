/**
 * The active session lives in IndexedDB so a reload, a crash or a closed tab loses nothing.
 * Every change is saved first, then its writes are queued in the outbox.
 */
import { useSyncExternalStore } from 'react'
import { getDb } from '../offline/db'
import { enqueue } from '../offline/outbox'
import type { ActiveSession, Change, QueuedWrite } from './state'

const KEY = 'current'

let current: ActiveSession | null | undefined // undefined: not loaded yet
const listeners = new Set<() => void>()

function emit(): void {
  for (const listener of listeners) listener()
}

async function load(): Promise<void> {
  current = (await (await getDb()).get('active', KEY)) ?? null
  emit()
}

let loading: Promise<void> | null = null

export function useActiveSession(): ActiveSession | null | undefined {
  loading ??= load()
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    () => current,
  )
}

async function persist(session: ActiveSession | null): Promise<void> {
  current = session
  emit()
  const db = await getDb()
  if (session) await db.put('active', session, KEY)
  else await db.delete('active', KEY)
}

async function queue(writes: QueuedWrite[]): Promise<void> {
  for (const write of writes) await enqueue(write)
}

// Changes run one after another, each on the latest state, so a late callback (such as the
// rest timer ending) can never overwrite a set logged a moment earlier.
let chain: Promise<void> = Promise.resolve()

function serial(task: () => Promise<void>): Promise<void> {
  chain = chain.then(task, task)
  return chain
}

async function latest(): Promise<ActiveSession | null> {
  await (loading ??= load())
  return current ?? null
}

/** Apply a change: save the session on the device, then queue its writes. */
export function apply(change: (session: ActiveSession) => Change): Promise<void> {
  return serial(async () => {
    const session = await latest()
    if (!session) return
    const result = change(session)
    await persist(result.session)
    await queue(result.writes)
  })
}

/** A change that only touches local state (warm-up ticks, rest timer, swaps). */
export function update(change: (session: ActiveSession) => ActiveSession): Promise<void> {
  return serial(async () => {
    const session = await latest()
    if (session) await persist(change(session))
  })
}

/** Begin a new session on the device. */
export function begin(change: Change): Promise<void> {
  return serial(async () => {
    await persist(change.session)
    await queue(change.writes)
  })
}

/** End the session on the device after queuing its final write. */
export function finish(write: (session: ActiveSession) => QueuedWrite): Promise<void> {
  return serial(async () => {
    const session = await latest()
    if (!session) return
    await queue([write(session)])
    await persist(null)
  })
}

/** Test helper. */
export function resetStoreForTests(): void {
  current = undefined
  loading = null
  chain = Promise.resolve()
}
