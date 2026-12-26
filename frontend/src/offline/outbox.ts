/**
 * The outbox: every write is stored in IndexedDB first and sent when the network allows.
 *
 * - Nothing is lost: a write leaves the outbox only after the server accepts it, or after the
 *   server rejects it for good (then it is kept in the "failed" store, never thrown away).
 * - Nothing is duplicated: writes are PUT/DELETE by ids the client made, so resending is safe.
 * - Order is kept: writes are sent oldest first, and sending stops at the first write that
 *   cannot go through yet, so a set never reaches the server before its session.
 * - A newer write to the same set replaces the waiting one in place (same queue position),
 *   so editing a set offline sends only its final state.
 */
import { getDb, type FailedOp, type OutboxOp } from './db'

export type Sender = (op: OutboxOp) => Promise<{ status: number; body?: unknown }>

export type FlushResult = {
  sent: number
  failed: number
  /** Why sending stopped early: offline, server error, or the login expired. */
  stoppedBy?: 'network' | 'server' | 'unauthorized'
}

type NewOp = Pick<OutboxOp, 'key' | 'method' | 'path' | 'body'> & {
  /** Replace a waiting write with the same key instead of adding a new one. */
  coalesce?: boolean
}

export async function enqueue(op: NewOp): Promise<void> {
  const db = await getDb()
  const tx = db.transaction('outbox', 'readwrite')
  const existing = op.coalesce ? await tx.store.index('by_key').get(op.key) : undefined
  if (existing) {
    await tx.store.put({
      ...existing,
      method: op.method,
      path: op.path,
      body: op.body,
      version: existing.version + 1,
    })
  } else {
    await tx.store.add({
      key: op.key,
      method: op.method,
      path: op.path,
      body: op.body,
      createdAt: new Date().toISOString(),
      version: 0,
      attempts: 0,
    })
  }
  await tx.done
  notify()
}

export async function pending(): Promise<OutboxOp[]> {
  return (await getDb()).getAll('outbox')
}

export async function failed(): Promise<FailedOp[]> {
  return (await getDb()).getAll('failed')
}

export async function dismissFailed(id: number): Promise<void> {
  await (await getDb()).delete('failed', id)
  notify()
}

let flushing: Promise<FlushResult> | null = null

/** Send waiting writes in order. Concurrent calls share one run. */
export function flush(send: Sender): Promise<FlushResult> {
  flushing ??= run(send).finally(() => {
    flushing = null
  })
  return flushing
}

async function run(send: Sender): Promise<FlushResult> {
  const db = await getDb()
  const result: FlushResult = { sent: 0, failed: 0 }
  for (;;) {
    const cursor = await db.transaction('outbox').store.openCursor()
    const op = cursor?.value
    if (!op || op.id === undefined) break

    let status: number
    let body: unknown
    try {
      ;({ status, body } = await send(op))
    } catch (error) {
      await bump(op, String(error))
      result.stoppedBy = 'network'
      break
    }

    if (status === 401) {
      result.stoppedBy = 'unauthorized'
      break
    }
    if (status >= 500 || status === 408 || status === 429) {
      await bump(op, `HTTP ${status}`)
      result.stoppedBy = 'server'
      break
    }

    const tx = db.transaction(['outbox', 'failed'], 'readwrite')
    const current = await tx.objectStore('outbox').get(op.id)
    const replaced = current !== undefined && current.version !== op.version
    if (status >= 400) {
      // The server will never accept this write. Keep it where the user can see it.
      await tx.objectStore('failed').put({
        ...op,
        failedAt: new Date().toISOString(),
        status,
        response: body,
      })
      result.failed++
    } else {
      result.sent++
    }
    // A write replaced while it was being sent stays: its newer version goes next.
    if (!replaced) await tx.objectStore('outbox').delete(op.id)
    await tx.done
    notify()
  }
  return result
}

async function bump(op: OutboxOp, error: string): Promise<void> {
  const db = await getDb()
  const current = await db.get('outbox', op.id!)
  if (current)
    await db.put('outbox', { ...current, attempts: current.attempts + 1, lastError: error })
}

// --- Change notifications, for the sync indicator ------------------------------------------

const listeners = new Set<() => void>()

export function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

function notify(): void {
  for (const listener of listeners) listener()
}
