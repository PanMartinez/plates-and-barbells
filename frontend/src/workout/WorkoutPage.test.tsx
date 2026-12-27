import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { expect, it } from 'vitest'
import { exercise, item, plan } from './fixtures'
import { startSession } from './state'
import { begin } from './store'
import WorkoutPage from './WorkoutPage'

const target = {
  id: 't',
  exercise_id: 'x',
  weight: 40,
  sets: 1,
  reps: 8,
  seconds: null,
  status: 'accepted' as const,
  source: 'rules' as const,
  reason: 'Same weight again.',
}

it('opens one exercise at a time and moves on when it is finished', async () => {
  const items = ['Row', 'Press', 'Squat'].map((name) => {
    const e = exercise({ id: name, name })
    return item({ item_id: name, exercise: e, target: { ...target, exercise_id: name } })
  })
  await begin(startSession(plan(items), 'session', new Date()))
  render(
    <MemoryRouter>
      <WorkoutPage />
    </MemoryRouter>,
  )
  const row = await screen.findByRole('region', { name: 'Row' })
  expect(within(row).getByText('Same weight again.')).toBeInTheDocument()
  expect(screen.getAllByRole('button', { name: /^Log set/ })).toHaveLength(1)

  // Out of order: the machine for the second exercise is taken.
  await userEvent.click(screen.getByRole('button', { name: /Squat/ }))
  expect(screen.queryByRole('region', { name: 'Row' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Log set 1' }))
  await userEvent.click(await screen.findByRole('button', { name: '2' }))

  expect(await screen.findByRole('region', { name: 'Row' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Squat.*Done/ })).toBeInTheDocument()
  expect(screen.getByText(/1 of 3 sets done/)).toBeInTheDocument()
})
