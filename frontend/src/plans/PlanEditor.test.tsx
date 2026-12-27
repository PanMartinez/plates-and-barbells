import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, expect, it, vi } from 'vitest'
import { loadDraft, resetDbForTests } from '../offline/db'
import { exercise } from '../workout/fixtures'
import { emptyPlan, toDef, type Plan } from './draft'
import PlanEditor from './PlanEditor'
import PlanOverview from './PlanOverview'
import ReviewPage from './ReviewPage'
import WorkoutEditor from './WorkoutEditor'

const server = vi.hoisted(() => {
  const handler: { respond: (request: Request) => Promise<Response> } = {
    respond: () => Promise.reject(new Error('not set')),
  }
  globalThis.fetch = (input) => handler.respond(input as Request)
  return handler
})

const row = exercise()
const curl = exercise({ id: 'ex-curl', key: 'curl', name: 'Curl', muscle_group: 'arms' })
const saved: Plan = {
  ...emptyPlan('2027-01-04'),
  id: 'p',
  name: 'Strength',
  exercises: [toDef(row)],
  workouts: [
    {
      id: 'gym_a',
      name: 'Gym A',
      optional: false,
      items: [
        { id: 'row', exercise: 'row', sets: 3, reps: [8, 12], rest_seconds: 90, per_side: false },
      ],
    },
  ],
}
let imported: Array<{ search: string; body: Plan }> = []
let valid = true

beforeEach(async () => {
  await resetDbForTests()
  imported = []
  valid = true
  server.respond = async (request) => {
    const { pathname, search } = new URL(request.url)
    if (pathname === '/exercises') return Response.json([row, curl])
    if (pathname === '/programs') return Response.json([{ id: 'x', key: 'strength' }])
    if (pathname.endsWith('/package')) return Response.json(saved)
    const body = (await request.json()) as Plan
    if (pathname === '/packages/import') imported.push({ search, body })
    const issue = {
      path: 'workouts[0].items',
      message: 'Too short.',
      fix: 'Add one.',
      severity: 'error',
    }
    return Response.json({
      valid,
      format: 'training-plan',
      errors: valid ? [] : [issue],
      warnings: [],
      preview: valid
        ? {
            action: 'update',
            target_name: body.name,
            will_activate: true,
            changes: [],
            clashes: [],
          }
        : null,
    })
  }
})

function open(path: string) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/plans" element={<p>All plans</p>} />
          <Route path="/plans/:programId" element={<PlanEditor />}>
            <Route index element={<PlanOverview />} />
            <Route path="workouts/:index" element={<WorkoutEditor />} />
            <Route path="review" element={<ReviewPage />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}
const press = async (name: string | RegExp) =>
  userEvent.click(await screen.findByRole('button', { name }))

it('edits a workout, survives leaving, and saves the same slot', async () => {
  open('/plans/123')
  await press(/Gym A/)
  await press(/Chest-supported row/)
  await userEvent.selectOptions(screen.getByLabelText('Exercise or ladder'), 'curl')
  await press('More Sets')
  await press('More Rest after a set, s')
  await waitFor(async () => expect(await loadDraft<Plan>('123')).not.toBeNull())
  cleanup() // the app is closed

  open('/plans/123')
  expect(await screen.findByText(/Unsaved changes/)).toBeInTheDocument()
  await press('Review and save')
  await press('Save plan')
  expect(await screen.findByText('All plans')).toBeInTheDocument()
  expect(imported[0]!.search).toBe('?mode=update')
  expect(imported[0]!.body.workouts[0]!.items[0]).toMatchObject({
    id: 'row',
    exercise: 'curl',
    sets: 4,
    rest_seconds: 105,
  })
  expect(imported[0]!.body.exercises.map((e) => e.id)).toEqual(['curl'])
  expect(await loadDraft('123')).toBeNull()
})

it('a new plan never takes the id of an existing one', async () => {
  open('/plans/new')
  await userEvent.type(await screen.findByLabelText('Name'), 'Strength')
  await press('Review and save')
  await press('Save plan')
  await waitFor(() => expect(imported).toHaveLength(1))
  expect(imported[0]).toMatchObject({ search: '?mode=copy', body: { id: 'strength_2' } })
})

it('shows what to fix and offers no save', async () => {
  valid = false
  open('/plans/123/review')
  expect(await screen.findByText('Gym A, items')).toBeInTheDocument()
  expect(screen.getByText('Add one.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Save plan' })).toBeNull()
})
