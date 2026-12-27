import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { PainEntry } from '../api/client'
import { resetDbForTests } from '../offline/db'
import { pending } from '../offline/outbox'
import PainsPage from './PainsPage'
import { sortPains } from './store'

const server = vi.hoisted(() => {
  const handler: { respond: () => Promise<Response> } = {
    respond: () => Promise.reject(new Error('not set')),
  }
  globalThis.fetch = () => handler.respond()
  return handler
})

const knee: PainEntry = {
  id: 'p1',
  kind: 'contusion',
  body_area: 'Left knee',
  severity: 4,
  started_on: '2027-01-04',
  healed_on: null,
  note: null,
}

beforeEach(() => {
  server.respond = async () => Response.json([knee])
})
afterEach(resetDbForTests)

const open = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <PainsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
const press = async (name: string | RegExp) =>
  userEvent.click(await screen.findByRole('button', { name }))

it('logs an entry through the outbox and shows it at once', async () => {
  open()
  await screen.findByText('Left knee')
  await press('Log a pain or injury')
  const save = screen.getByRole('button', { name: 'Save entry' })
  await userEvent.selectOptions(screen.getByLabelText('What is it'), 'strain')
  await userEvent.type(screen.getByLabelText('Where'), ' Right elbow ')
  expect(save).toBeDisabled()
  await userEvent.click(
    within(screen.getByRole('group', { name: 'How bad' })).getByRole('button', { name: '3' }),
  )
  await userEvent.click(save)
  await screen.findByRole('button', { name: /Right elbow/ })
  expect(screen.getByRole('button', { name: /Left knee/ })).toBeInTheDocument()
  const [write] = await pending()
  expect(write).toMatchObject({
    method: 'PUT',
    body: { kind: 'strain', body_area: 'Right elbow', severity: 3, healed_on: null, note: null },
  })
  expect(write!.path).toMatch(/^\/pains\/.+/)
})

it('marks an entry as healed, and refuses a date before it began', async () => {
  open()
  await press(/Left knee/)
  await press('Healed')
  const date = screen.getByLabelText('Healed on')
  await userEvent.clear(date)
  await userEvent.type(date, '2027-01-03')
  expect(screen.getByRole('button', { name: 'Save entry' })).toBeDisabled()
  await userEvent.clear(date)
  await userEvent.type(date, '2027-01-09')
  await press('Save entry')
  await screen.findByText('Nothing open.')
  expect((await pending())[0]).toMatchObject({
    path: '/pains/p1',
    body: { healed_on: '2027-01-09' },
  })
})

it('deletes only after asking', async () => {
  open()
  await press(/Left knee/)
  await press('Delete')
  expect(await pending()).toHaveLength(0)
  await press('Delete')
  await waitFor(async () =>
    expect(await pending()).toMatchObject([{ method: 'DELETE', path: '/pains/p1' }]),
  )
  expect(screen.queryByText('Left knee')).not.toBeInTheDocument()
})

it('lists open entries first, then the newest', () => {
  const healed = { ...knee, id: 'p2', started_on: '2027-02-01', healed_on: '2027-02-03' }
  const newer = { ...knee, id: 'p3', started_on: '2027-01-10' }
  expect(sortPains([healed, knee, newer]).map((e) => e.id)).toEqual(['p3', 'p1', 'p2'])
})
