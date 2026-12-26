import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, expect, it, vi } from 'vitest'
import type { TargetOut } from '../api/client'
import { exercise, item, plan } from './fixtures'
import TargetsPage from './TargetsPage'

// The API client takes hold of fetch when it is imported, so the stand-in must be there first.
const server = vi.hoisted(() => {
  const handler: { respond: (request: Request) => Promise<Response> } = {
    respond: () => Promise.reject(new Error('not set')),
  }
  globalThis.fetch = (input) => handler.respond(input as Request)
  return handler
})

const target: TargetOut = {
  id: 't1',
  exercise_id: 'ex-row',
  weight: 62.5,
  sets: 3,
  reps: 8,
  seconds: null,
  status: 'proposed',
  source: 'rules',
  reason: '+2.5 kg: every set reached 12 reps.',
}

const requests: Array<{ method: string; path: string; body: unknown }> = []
let current = plan()

beforeEach(() => {
  requests.length = 0
  server.respond = async (input) => {
    const { pathname } = new URL(input.url)
    if (input.method === 'GET') return Response.json(current)
    requests.push({ method: input.method, path: pathname, body: await input.json() })
    return Response.json(pathname.includes('ladders') ? {} : [target])
  }
})

function open() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/targets/tpl-a']}>
        <Routes>
          <Route path="/targets/:templateId" element={<TargetsPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

it('accepts exactly the targets that are shown', async () => {
  current = plan([item({ target })])
  open()
  expect(await screen.findByText(/every set reached 12 reps/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Accept all 1' }))
  expect(requests).toEqual([{ method: 'POST', path: '/targets/accept', body: { ids: ['t1'] } }])
})

it('takes a suggestion from Claude only when asked to', async () => {
  const press = exercise({ id: 'press', name: 'Machine press' })
  const suggestion = {
    ...target,
    id: 's1',
    exercise_id: 'press',
    source: 'ai' as const,
    weight: 40,
    reason: 'Easier on the shoulder.',
    exercise: press,
    is_swap: true,
  }
  current = plan([item({ target, suggestion })])
  open()
  expect(await screen.findByText(/Claude suggests 3 × 8 at 40 kg/)).toBeInTheDocument()
  expect(screen.getByText('3 × 8 at 62.5 kg')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Dismiss' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Use this' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Accept all 1, 1 from Claude' }))
  expect(requests.map((r) => [r.path, r.body])).toEqual([
    ['/targets/dismiss', { ids: ['s1'] }],
    ['/targets/accept', { ids: ['s1'] }],
    ['/targets/accept', { ids: ['s1'] }],
  ])
})

it('saves an edited target', async () => {
  current = plan([item({ target })])
  open()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit Chest-supported row' }))
  await userEvent.click(screen.getByRole('button', { name: 'More weight' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(requests).toEqual([
    {
      method: 'PUT',
      path: '/items/item-row/target',
      body: { weight: 65, sets: 3, reps: 8, seconds: null },
    },
  ])
})

it('moves a ladder only when confirmed, with an editable first weight', async () => {
  const press = exercise({ id: 'press', name: 'Dumbbell press', increment: 2 })
  const move = { stage: 2, exercise: press, weight: 10, reason: 'Open since week 4.' }
  const ladder = {
    id: 'l1',
    key: 'l',
    name: 'Press',
    note: null,
    current_stage: 1,
    stages: [],
    move,
  }
  current = plan([item({ ladder })])
  open()
  await userEvent.click(await screen.findByRole('button', { name: 'More first weight' }))
  expect(requests).toEqual([])
  await userEvent.click(screen.getByRole('button', { name: 'Move up to stage 2' }))
  expect(requests).toEqual([
    { method: 'PUT', path: '/ladders/l1/stage', body: { stage: 2, weight: 12 } },
  ])
})
