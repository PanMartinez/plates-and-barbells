import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, expect, it, vi } from 'vitest'
import type { SessionOut, SetOut } from '../api/client'
import { exercise } from '../workout/fixtures'
import SessionPage from './SessionPage'

const server = vi.hoisted(() => {
  const handler: { respond: (request: Request) => Promise<Response> } = {
    respond: () => Promise.reject(new Error('not set')),
  }
  globalThis.fetch = (input) => handler.respond(input as Request)
  return handler
})

const set = (n: number, reps: number): SetOut => ({
  id: `set-${n}`,
  session_id: 's1',
  template_item_id: 'item-row',
  exercise_id: 'ex-row',
  set_number: n,
  set_type: 'working',
  weight: 60,
  reps,
  seconds: null,
  rir: 2,
  performed_at: `2027-01-04T17:0${n}:00Z`,
})
const session: SessionOut = {
  id: 's1',
  template_id: 'tpl-a',
  template_name: 'Gym A',
  program_id: 'p',
  program_week: 1,
  started_at: '2027-01-04T17:00:00Z',
  ended_at: '2027-01-04T18:00:00Z',
  status: 'completed',
  sets: [set(1, 12), set(2, 21)],
  exercises: [exercise()],
  report: null,
  notes: [],
}
let writes: Array<{ method: string; path: string; body: Record<string, unknown> | null }> = []

beforeEach(() => {
  writes = []
  server.respond = async (request) => {
    if (request.method === 'GET') return Response.json(session)
    const text = await request.text()
    writes.push({
      method: request.method,
      path: new URL(request.url).pathname,
      body: text ? JSON.parse(text) : null,
    })
    return request.method === 'DELETE' ? new Response(null, { status: 204 }) : Response.json({})
  }
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/history/s1']}>
        <Routes>
          <Route path="/history/:sessionId" element={<SessionPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
})
const press = async (name: string | RegExp) =>
  userEvent.click(await screen.findByRole('button', { name }))

it('corrects a set and keeps everything else about it', async () => {
  await press(/60 × 21/)
  await userEvent.clear(screen.getByLabelText('reps'))
  await userEvent.type(screen.getByLabelText('reps'), '12')
  await press('Save set')
  expect(writes).toMatchObject([
    {
      method: 'PUT',
      path: '/sessions/s1/sets/set-2',
      body: {
        reps: 12,
        weight: 60,
        rir: 2,
        template_item_id: 'item-row',
        performed_at: '2027-01-04T17:02:00Z',
      },
    },
  ])
})

it('adds and deletes sets', async () => {
  await press('+ Add set')
  await press('Save set')
  expect(writes[0]).toMatchObject({ method: 'PUT', body: { set_number: 3, rir: null } })
  expect(writes[0]!.path).not.toContain('set-2')
  await press(/60 × 12/)
  await press('Delete')
  expect(writes[1]).toMatchObject({ method: 'DELETE', path: '/sessions/s1/sets/set-1' })
})

it('corrects next-day pain, and leaving a workout out asks first', async () => {
  await press('0')
  expect(writes).toMatchObject([{ path: '/sessions/s1/pain-next-day', body: { pain: 0 } }])
  await press('Do not count this workout')
  expect(writes).toHaveLength(1)
  await press('Leave out')
  expect(writes[1]).toMatchObject({ path: '/sessions/s1', body: { status: 'abandoned' } })
})
