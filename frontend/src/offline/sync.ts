/**
 * Decides when to send the outbox: right after a write, when the connection comes back, when
 * the app returns to the foreground, and every few seconds while writes are waiting. There is
 * no background sync (iOS has none); writes made in the gym go out the next time the app runs
 * with a connection.
 */
import { useSyncExternalStore } from 'react'
import { API_URL } from '../api/client'
import { getToken } from '../auth/token'
import type { OutboxOp } from './db'
import { failed, flush, pending, subscribe, type FlushResult, type Sender } from './outbox'

const RETRY_MS = 10_000

export type SyncState = {
  waiting: number
  failed: number
  online: boolean
  lastResult?: FlushResult
  needsLogin: boolean
}

let state: SyncState = { waiting: 0, failed: 0, online: navigator.onLine, needsLogin: false }
const listeners = new Set<() => void>()

function setState(patch: Partial<SyncState>): void {
  state = { ...state, ...patch }
  for (const listener of listeners) listener()
}

export const fetchSender: Sender = async (op: OutboxOp) => {
  const token = getToken()
  if (!token) return { status: 401 }
  const response = await fetch(API_URL + op.path, {
    method: op.method,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(op.body === undefined ? {} : { 'Content-Type': 'application/json' }),
    },
    body: op.body === undefined ? undefined : JSON.stringify(op.body),
  })
  let body: unknown
  try {
    body = await response.json()
  } catch {
    body = undefined
  }
  return { status: response.status, body }
}

async function refreshCounts(): Promise<void> {
  const [waiting, broken] = await Promise.all([pending(), failed()])
  setState({ waiting: waiting.length, failed: broken.length })
}

let timer: ReturnType<typeof setTimeout> | undefined

export async function syncNow(): Promise<FlushResult> {
  clearTimeout(timer)
  const result = await flush(fetchSender)
  await refreshCounts()
  setState({ lastResult: result, needsLogin: result.stoppedBy === 'unauthorized' })
  if (state.waiting > 0 && result.stoppedBy !== 'unauthorized') {
    timer = setTimeout(() => void syncNow(), RETRY_MS)
  }
  return result
}

let started = false

/** Start watching for chances to sync. Safe to call more than once. */
export function startSync(): void {
  if (started) return
  started = true
  subscribe(() => {
    void refreshCounts()
    queueMicrotask(() => void syncNow())
  })
  window.addEventListener('online', () => {
    setState({ online: true })
    void syncNow()
  })
  window.addEventListener('offline', () => setState({ online: false }))
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') void syncNow()
  })
  void syncNow()
}

export function useSyncState(): SyncState {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    () => state,
  )
}
