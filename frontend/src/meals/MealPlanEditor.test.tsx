import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, expect, it, vi } from 'vitest'
import { loadDraft, resetDbForTests } from '../offline/db'
import { mealPlan, oats } from './fixtures'
import MealPlanEditor from './MealPlanEditor'
import type { MealPlanDef } from './meals'

const server = vi.hoisted(() => {
  const handler: { respond: (request: Request) => Promise<Response> } = {
    respond: () => Promise.reject(new Error('not set')),
  }
  globalThis.fetch = (input) => handler.respond(input as Request)
  return handler
})

let writes: Array<{ method: string; path: string; body: MealPlanDef }> = []
beforeEach(async () => {
  await resetDbForTests()
  writes = []
  server.respond = async (request) => {
    const path = new URL(request.url).pathname
    if (request.method !== 'GET')
      writes.push({ method: request.method, path, body: await request.json() })
    const omelette = { ...oats, id: 'r-om', key: 'omelette', name: 'Omelette' }
    return Response.json(path === '/recipes' ? [oats, omelette] : mealPlan())
  }
})

function open(id: string) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[`/meals/plans/${id}`]}>
        <Routes>
          <Route path="/meals/plans" element={<p>All meal plans</p>} />
          <Route path="/meals/plans/:planId" element={<MealPlanEditor />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}
const press = async (name: string | RegExp) =>
  userEvent.click(await screen.findByRole('button', { name }))

it('changes a meal, copies a day, survives leaving and saves the whole menu', async () => {
  open('p1')
  await press('Monday')
  await press(/Skyr oats/)
  await userEvent.selectOptions(screen.getByLabelText('Recipe'), 'omelette')
  await press('Wednesday')
  await userEvent.selectOptions(screen.getByLabelText('Copy a day here'), 'mon')
  await waitFor(async () =>
    expect((await loadDraft<MealPlanDef>('meal:p1'))?.plan.days).toHaveLength(3),
  )
  cleanup()

  open('p1')
  expect(await screen.findByText(/Unsaved changes/)).toBeInTheDocument()
  await press('Save meal plan')
  expect(await screen.findByText('All meal plans')).toBeInTheDocument()
  expect(writes).toHaveLength(1)
  expect(writes[0]).toMatchObject({ method: 'PUT', path: '/meal-plans/p1' })
  expect(writes[0]!.body.days!.map((d) => [d.day, d.meals[0]!.recipe])).toEqual([
    ['mon', 'omelette'],
    ['tue', 'oats'],
    ['wed', 'omelette'],
  ])
  expect(await loadDraft('meal:p1')).toBeNull()
})

it('creates a plan with prep', async () => {
  open('new')
  await userEvent.type(await screen.findByLabelText('Name'), 'Cut')
  await press('Sunday')
  await press('+ Add prep for Sunday')
  await userEvent.type(screen.getByLabelText('Prep', { selector: 'textarea' }), 'Cook')
  await userEvent.type(screen.getByLabelText('Steps, one per line'), 'Boil.{Enter}{Enter}Cool.')
  await press('Save meal plan')
  await waitFor(() => expect(writes).toHaveLength(1))
  expect(writes[0]).toMatchObject({
    method: 'POST',
    body: {
      name: 'Cut',
      prep_sessions: [{ day: 'sun', title: 'Cook', steps: ['Boil.', 'Cool.'] }],
    },
  })
})
