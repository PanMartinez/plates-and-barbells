import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { exercise } from './fixtures'
import SetTable from './SetTable'
import type { LocalSet } from './state'

const logged: LocalSet = {
  id: 's1',
  itemId: 'item-row',
  exerciseId: 'ex-row',
  setNumber: 1,
  weight: 40,
  reps: 10,
  seconds: null,
  rir: null,
  performedAt: '2027-01-04T17:00:00Z',
}
const draft = { weight: 40, reps: 10, seconds: null }

function show(over: Partial<ComponentProps<typeof SetTable>> = {}) {
  const props = {
    exercise: exercise(),
    units: 'kg',
    sets: [{ number: 1, draft }],
    current: 1,
    askRirFor: null,
    targetRir: 2,
    onConfirm: vi.fn(),
    onRir: vi.fn(),
    onDelete: vi.fn(),
    onFocus: vi.fn(),
    ...over,
  }
  const view = render(<SetTable {...props} />)
  return {
    ...props,
    update: (next: Partial<typeof props>) => view.rerender(<SetTable {...props} {...next} />),
  }
}
const button = (name: string | RegExp) => screen.getByRole('button', { name })

describe('SetTable', () => {
  it('one tap confirms the pre-filled values', async () => {
    const { onConfirm } = show()
    await userEvent.click(button('Log set 1'))
    expect(onConfirm).toHaveBeenCalledWith(1, draft)
  })

  it('steppers change weight by the increment and reps by one', async () => {
    const { onConfirm } = show()
    await userEvent.click(button('More weight'))
    await userEvent.click(button('Less reps'))
    expect(screen.getByLabelText('weight')).toHaveValue('42.5')
    await userEvent.click(button('Log set 1'))
    expect(onConfirm).toHaveBeenCalledWith(1, { weight: 42.5, reps: 9, seconds: null })
  })

  it('a first session needs a weight before it can be confirmed', async () => {
    show({ sets: [{ number: 1, draft: { weight: null, reps: 8, seconds: null } }] })
    expect(button('Log set 1')).toBeDisabled()
    await userEvent.type(screen.getByLabelText('weight'), '27,5')
    expect(button('Log set 1')).toBeEnabled()
  })

  it('bodyweight exercises show reps only', () => {
    show({
      exercise: exercise({ tracking: 'bodyweight_reps', increment: 0 }),
      sets: [{ number: 1, draft: { weight: null, reps: 8, seconds: null } }],
    })
    expect(screen.queryByLabelText('weight')).toBeNull()
    expect(screen.queryByText('Weight')).toBeNull()
    expect(screen.getByLabelText('reps')).toHaveValue('8')
  })

  it('timed exercises step by five seconds', async () => {
    const { onConfirm } = show({
      exercise: exercise({ tracking: 'time', increment: 0 }),
      sets: [{ number: 1, draft: { weight: null, reps: null, seconds: 30 } }],
    })
    await userEvent.click(button('More seconds'))
    await userEvent.click(button('Log set 1'))
    expect(onConfirm).toHaveBeenCalledWith(1, { weight: null, reps: null, seconds: 35 })
  })

  it('marks only the current set, and follows a changed pre-fill', () => {
    const { update } = show({
      sets: [
        { number: 1, logged, draft },
        { number: 2, draft },
        { number: 3, draft },
      ],
      current: 2,
    })
    const current = screen
      .getAllByRole('button')
      .filter((b) => b.getAttribute('aria-current') === 'step')
    expect(current.map((b) => b.textContent)).toEqual(['24010Now'])
    update({ sets: [{ number: 2, draft: { ...draft, weight: 50 } }], current: 2 })
    expect(screen.getByLabelText('weight')).toHaveValue('50')
  })

  it('after a set, asks for reps in reserve before the next set, and can be skipped', async () => {
    const { onRir } = show({
      sets: [
        { number: 1, logged, draft },
        { number: 2, draft },
      ],
      current: 2,
      askRirFor: 's1',
    })
    expect(screen.queryByRole('button', { name: 'Log set 2' })).toBeNull()
    expect(screen.getAllByRole('button', { name: /^[0-3]$|^4\+$/ })).toHaveLength(5)
    await userEvent.click(button('4+'))
    expect(onRir).toHaveBeenCalledWith('s1', 4)
    await userEvent.click(button('Skip'))
    expect(onRir).toHaveBeenLastCalledWith('s1', null)
  })

  it('a logged set can be reopened, edited and saved, or deleted', async () => {
    const { onConfirm, onDelete } = show({
      sets: [{ number: 1, logged, draft }],
      current: undefined,
    })
    await userEvent.click(button(/40 × 10/))
    await userEvent.click(button('More reps'))
    await userEvent.click(button('Save set 1'))
    expect(onConfirm).toHaveBeenCalledWith(1, { weight: 40, reps: 11, seconds: null })
    await userEvent.click(button(/40 × 10/))
    await userEvent.click(button('Delete'))
    expect(onDelete).toHaveBeenCalledWith('s1')
  })

  it('names the exercise of a set logged before a swap', () => {
    show({
      sets: [{ number: 1, logged, loggedAs: exercise({ name: 'Cable row' }), draft }],
      current: undefined,
    })
    expect(screen.getByText('Cable row 40 × 10')).toBeInTheDocument()
  })
})
