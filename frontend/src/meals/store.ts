/**
 * The active meal plan, kept on the device so that the menu and the shopping list work in a
 * shop without signal. Ticks and list edits change the local copy at once and go to the server
 * through the outbox. While any are waiting, the local copy is the truth.
 */
import { useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useRef } from 'react'
import { ApiError, api, unwrap, type MealPlanDetail, type MealsOut } from '../api/client'
import { loadMeals, saveMeals } from '../offline/db'
import { enqueue, pending } from '../offline/outbox'
import { syncNow, useSyncState } from '../offline/sync'
import type { ShoppingItemOut } from '../api/client'
import { sameName } from './meals'

const KEY = ['meals']
const PATH = '/meal-plans/'

/** Counts local changes, so that a read which started before one does not undo it. */
let changes = 0

async function fetchMeals(client: QueryClient): Promise<MealsOut> {
  const local = async () => client.getQueryData<MealsOut>(KEY) ?? (await loadMeals())
  const waiting = (await pending()).some((op) => op.path.startsWith(PATH))
  const saved = await local()
  if (waiting && saved) return saved
  const before = changes
  try {
    const fresh = unwrap(await api.GET('/meals'))
    if (before !== changes) return (await local()) ?? fresh
    await saveMeals(fresh)
    return fresh
  } catch (error) {
    if (saved && !(error instanceof ApiError && error.status < 500)) return saved
    throw error
  }
}

type Write = { method: 'PUT' | 'DELETE'; path: string; body?: unknown }

export function useMeals() {
  const client = useQueryClient()
  const { waiting } = useSyncState()
  const query = useQuery({ queryKey: KEY, queryFn: () => fetchMeals(client) })

  // Once everything is sent, read back what the server made of it.
  const wasWaiting = useRef(false)
  useEffect(() => {
    if (wasWaiting.current && waiting === 0) void client.invalidateQueries({ queryKey: KEY })
    wasWaiting.current = waiting > 0
  }, [waiting, client])

  const actions = useMemo(() => {
    function change(edit: (plan: MealPlanDetail) => MealPlanDetail, write: Write) {
      const plan = client.getQueryData<MealsOut>(KEY)?.plan
      if (!plan) return
      changes++
      const next = { plan: edit(plan) }
      client.setQueryData(KEY, next)
      void saveMeals(next)
      // Never merged with a waiting write: a tick, "clear ticks" and a tick must stay in order.
      void enqueue({ ...write, key: `meals:${write.path}`, path: `${PATH}${plan.id}${write.path}` })
    }
    const shopping =
      (edit: (items: ShoppingItemOut[]) => ShoppingItemOut[]) => (plan: MealPlanDetail) => ({
        ...plan,
        shopping: edit(plan.shopping),
      })
    const steps =
      (match: (prepId: string, stepId: string) => boolean, done: boolean) =>
      (plan: MealPlanDetail) => ({
        ...plan,
        prep_sessions: plan.prep_sessions.map((p) => ({
          ...p,
          steps: p.steps.map((s) => (match(p.id, s.id) ? { ...s, done } : s)),
        })),
      })
    return {
      /** Add an item, or replace the one with the same id. */
      putItem(item: ShoppingItemOut) {
        change(
          shopping((items) =>
            items.some((i) => i.id === item.id)
              ? items.map((i) => (i.id === item.id ? item : i))
              : [...items, item],
          ),
          {
            method: 'PUT',
            path: `/shopping/${item.id}`,
            body: {
              name: item.name,
              amount: item.amount,
              unit: item.unit,
              section: item.section,
              note: item.note,
              pantry: item.pantry,
              checked: item.checked,
            },
          },
        )
      },
      removeItem(id: string) {
        change(
          shopping((items) => items.filter((i) => i.id !== id)),
          { method: 'DELETE', path: `/shopping/${id}` },
        )
      },
      clearTicks() {
        change(
          shopping((items) => items.map((i) => ({ ...i, checked: false }))),
          { method: 'DELETE', path: '/shopping-ticks' },
        )
      },
      tickStep(id: string, done: boolean) {
        change(
          steps((_, stepId) => stepId === id, done),
          { method: 'PUT', path: `/prep-steps/${id}`, body: { done } },
        )
      },
      clearPrep(id: string) {
        change(
          steps((prepId) => prepId === id, false),
          { method: 'DELETE', path: `/prep-ticks/${id}` },
        )
      },
    }
  }, [client])

  return { query, plan: query.data?.plan, ...actions }
}

/** Another item with this name and unit: the list has one line for each. */
export function findDuplicate(items: ShoppingItemOut[], item: ShoppingItemOut) {
  return items.find(
    (i) => i.id !== item.id && sameName(i.name, item.name) && sameName(i.unit, item.unit),
  )
}

/** Changes made on the server must not overtake ticks still on this phone. */
export async function allSent(): Promise<boolean> {
  await syncNow()
  return (await pending()).length === 0
}
export const NOT_SENT = 'Some changes on this phone are not saved yet. Try again with a connection.'
