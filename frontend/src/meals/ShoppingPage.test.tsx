import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, it, vi } from 'vitest'
import type { MealPlanDetail } from '../api/client'
import { resetDbForTests } from '../offline/db'
import { pending } from '../offline/outbox'
import { mealPlan, shoppingItem } from './fixtures'
import ShoppingPage from './ShoppingPage'

const server = vi.hoisted(() => {
  const handler: { respond: (request: Request) => Promise<Response> } = {
    respond: () => Promise.reject(new Error('not set')),
  }
  globalThis.fetch = (input) => handler.respond(input as Request)
  return handler
})

let plan: MealPlanDetail
beforeEach(async () => {
  await resetDbForTests()
  plan = mealPlan()
  server.respond = () => Promise.resolve(Response.json({ plan }))
})

function open() {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter>
        <ShoppingPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}
const press = async (name: string | RegExp) =>
  userEvent.click(await screen.findByRole('button', { name }))

it('ticks work offline, keep their order and survive a restart', async () => {
  open()
  await press(/Skyr/)
  server.respond = () => Promise.reject(new TypeError('offline'))
  await press('Clear ticks')
  await press('Clear ticks') // confirm
  await press(/Eggs/)
  await waitFor(async () =>
    expect((await pending()).map((op) => `${op.method} ${op.path}`)).toEqual([
      'PUT /meal-plans/p1/shopping/i-skyr',
      'DELETE /meal-plans/p1/shopping-ticks',
      'PUT /meal-plans/p1/shopping/i-eggs',
    ]),
  )
  cleanup()

  // The server answers again but has not received the ticks: the phone knows better.
  server.respond = () => Promise.resolve(Response.json({ plan }))
  open()
  expect(await screen.findByRole('button', { name: /Eggs.*done/ })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Skyr/ })).not.toHaveAccessibleName(/done/)
})

it('adds an item, and refuses one that is already there', async () => {
  open()
  await press('Add an item')
  const name = screen.getByLabelText('Item')
  await userEvent.type(name, 'skyr')
  await userEvent.type(screen.getByLabelText('Unit'), 'g')
  expect(screen.getByRole('button', { name: 'Save item' })).toBeDisabled()
  await userEvent.clear(name)
  await userEvent.type(name, 'Coffee')
  await userEvent.type(screen.getByLabelText('amount'), '250')
  await press('Save item')
  expect(await screen.findByRole('button', { name: /Coffee/ })).toHaveTextContent('250 g')
  const [op] = await pending()
  expect(op!.body).toMatchObject({ name: 'Coffee', amount: 250, unit: 'g', section: 'Other' })
})

it('offers the amount the menu needs', async () => {
  plan = mealPlan({ shopping: [shoppingItem({ needed: [{ amount: 2400, unit: 'g' }] })] })
  open()
  expect(await screen.findByText('Menu uses 2400 g')).toBeInTheDocument()
  await press('Edit items')
  await press(/Skyr/)
  await press(/Use what the menu needs/)
  await press('Save item')
  expect(screen.queryByText('Menu uses 2400 g')).toBeNull()
  expect((await pending())[0]!.body).toMatchObject({ amount: 2400 })
})
