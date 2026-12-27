/**
 * The pain and injury log. It works like the shopping list: a change shows at once, is kept on the
 * device and goes to the server through the outbox. While any are waiting, the local copy is the
 * truth.
 */
import { useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useRef } from 'react'
import { ApiError, api, unwrap, type PainEntry } from '../api/client'
import { loadPains, savePains } from '../offline/db'
import { enqueue, pending } from '../offline/outbox'
import { useSyncState } from '../offline/sync'

const KEY = ['pains']
const PATH = '/pains/'

/** Counts local changes, so that a read which started before one does not undo it. */
let changes = 0

const local = async (client: QueryClient) =>
  client.getQueryData<PainEntry[]>(KEY) ?? (await loadPains())

async function fetchPains(client: QueryClient): Promise<PainEntry[]> {
  const before = changes
  const waiting = (await pending()).some((op) => op.path.startsWith(PATH))
  const saved = await local(client)
  if (waiting && saved) return saved
  try {
    const fresh = unwrap(await api.GET('/pains'))
    if (before !== changes) return (await local(client)) ?? fresh
    await savePains(fresh)
    return fresh
  } catch (error) {
    if (saved && !(error instanceof ApiError && error.status < 500)) return saved
    throw error
  }
}

/** Open entries first, then the newest: the order the server uses. */
export function sortPains(entries: PainEntry[]): PainEntry[] {
  return [...entries].sort(
    (a, b) =>
      Number(a.healed_on !== null) - Number(b.healed_on !== null) ||
      b.started_on.localeCompare(a.started_on),
  )
}

export function usePains() {
  const client = useQueryClient()
  const { waiting } = useSyncState()
  const query = useQuery({ queryKey: KEY, queryFn: () => fetchPains(client) })

  // Once everything is sent, read back what the server made of it.
  const wasWaiting = useRef(false)
  useEffect(() => {
    if (wasWaiting.current && waiting === 0) void client.invalidateQueries({ queryKey: KEY })
    wasWaiting.current = waiting > 0
  }, [waiting, client])

  const actions = useMemo(() => {
    async function change(edit: (entries: PainEntry[]) => PainEntry[]) {
      changes++
      const next = sortPains(edit((await local(client)) ?? []))
      client.setQueryData(KEY, next)
      await savePains(next)
    }
    return {
      /** Add an entry, or replace the one with the same id. */
      async put(entry: PainEntry) {
        const { id, ...body } = entry
        await change((entries) => [...entries.filter((e) => e.id !== id), entry])
        await enqueue({
          key: `pain:${id}`,
          method: 'PUT',
          path: PATH + id,
          body,
          coalesce: true,
        })
      },
      async remove(id: string) {
        await change((entries) => entries.filter((e) => e.id !== id))
        await enqueue({ key: `pain:${id}`, method: 'DELETE', path: PATH + id, coalesce: true })
      },
    }
  }, [client])

  const entries = query.data ?? []
  return { query, entries, open: entries.filter((e) => e.healed_on === null), ...actions }
}
