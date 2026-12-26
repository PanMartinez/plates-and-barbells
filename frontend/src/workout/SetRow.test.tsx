import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { exercise } from './fixtures'
import SetRow from './SetRow'
import type { LocalSet } from './state'

const base = {
  setNumber: 1,
  exercise: exercise(),
  units: 'kg',
  logged: undefined,
  draft: { weight: 40, reps: 10, seconds: null },
  current: true,
  askRir: false,
  targetRir: 2,
  onConfirm: vi.fn(),
  onRir: vi.fn(),
  onDelete: vi.fn(),
  onFocus: vi.fn(),
}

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

describe('SetRow', () => {
  it('one tap confirms the pre-filled values', async () => {
    const onConfirm = vi.fn()
    render(<SetRow {...base} onConfirm={onConfirm} />)
    await userEvent.click(screen.getByRole('button', { name: /done/i }))
    expect(onConfirm).toHaveBeenCalledWith({ weight: 40, reps: 10, seconds: null })
  })

  it('steppers change weight by the increment and reps by one', async () => {
    const onConfirm = vi.fn()
    render(<SetRow {...base} onConfirm={onConfirm} />)
    await userEvent.click(screen.getByRole('button', { name: 'More weight' }))
    await userEvent.click(screen.getByRole('button', { name: 'Less reps' }))
    expect(screen.getByLabelText('weight')).toHaveValue('42.5')
    await userEvent.click(screen.getByRole('button', { name: /done/i }))
    expect(onConfirm).toHaveBeenCalledWith({ weight: 42.5, reps: 9, seconds: null })
  })

  it('a first session needs a weight before it can be confirmed', async () => {
    render(<SetRow {...base} draft={{ weight: null, reps: 8, seconds: null }} />)
    const done = screen.getByRole('button', { name: /done/i })
    expect(done).toBeDisabled()
    await userEvent.type(screen.getByLabelText('weight'), '27,5')
    expect(done).toBeEnabled()
  })

  it('bodyweight exercises show reps only', () => {
    render(
      <SetRow
        {...base}
        exercise={exercise({ tracking: 'bodyweight_reps', increment: 0 })}
        draft={{ weight: null, reps: 8, seconds: null }}
      />,
    )
    expect(screen.queryByLabelText('weight')).toBeNull()
    expect(screen.getByLabelText('reps')).toHaveValue('8')
  })

  it('timed exercises step by five seconds', async () => {
    const onConfirm = vi.fn()
    render(
      <SetRow
        {...base}
        exercise={exercise({ tracking: 'time', increment: 0 })}
        draft={{ weight: null, reps: null, seconds: 30 }}
        onConfirm={onConfirm}
      />,
    )
    await userEvent.click(screen.getByRole('button', { name: 'More seconds' }))
    await userEvent.click(screen.getByRole('button', { name: /done/i }))
    expect(onConfirm).toHaveBeenCalledWith({ weight: null, reps: null, seconds: 35 })
  })

  it('after a set, RIR chips ask once and can be skipped', async () => {
    const onRir = vi.fn()
    render(<SetRow {...base} logged={logged} askRir onRir={onRir} />)
    expect(screen.getAllByRole('button', { name: /^[0-3]$|^4\+$/ })).toHaveLength(5)
    await userEvent.click(screen.getByRole('button', { name: '4+' }))
    expect(onRir).toHaveBeenCalledWith(4)
    await userEvent.click(screen.getByRole('button', { name: 'Skip' }))
    expect(onRir).toHaveBeenLastCalledWith(null)
  })

  it('a logged set can be reopened, edited and saved, or deleted', async () => {
    const onConfirm = vi.fn()
    const onDelete = vi.fn()
    render(
      <SetRow
        {...base}
        logged={logged}
        current={false}
        onConfirm={onConfirm}
        onDelete={onDelete}
      />,
    )
    await userEvent.click(screen.getByRole('button', { name: /40 × 10/ }))
    await userEvent.click(screen.getByRole('button', { name: 'More reps' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(onConfirm).toHaveBeenCalledWith({ weight: 40, reps: 11, seconds: null })
    await userEvent.click(screen.getByRole('button', { name: /40 × 10/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
    expect(onDelete).toHaveBeenCalled()
  })
})
