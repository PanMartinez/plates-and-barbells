import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import PainCheckPanel from './PainCheckPanel'
import ReportForm from './ReportForm'

const pick = (question: RegExp, answer: string) =>
  userEvent.click(
    within(screen.getByRole('group', { name: question })).getByRole('button', { name: answer }),
  )

it('needs every score, then sends the whole report', async () => {
  const onSave = vi.fn()
  render(<ReportForm muscleGroups={['back', 'legs']} saving={false} onSave={onSave} />)
  const save = screen.getByRole('button', { name: 'Save report' })
  await pick(/pain/i, '0')
  await pick(/effort/i, '4')
  await pick(/energy/i, '3')
  expect(save).toBeDisabled()
  await pick(/sleep/i, '2')
  await pick(/legs/i, 'Strong')
  await userEvent.type(screen.getByLabelText('Note'), '  Good one ')
  await userEvent.click(save)
  expect(onSave).toHaveBeenCalledWith({
    pain: 0,
    effort: 4,
    energy: 3,
    sleep: 2,
    soreness: { back: 'none', legs: 'strong' },
    note: 'Good one',
  })
})

it('the pain score is optional, and a second tap takes it back', async () => {
  const onSave = vi.fn()
  render(<ReportForm muscleGroups={[]} saving={false} onSave={onSave} />)
  await pick(/pain/i, '3')
  await pick(/pain/i, '3')
  for (const question of [/effort/i, /energy/i, /sleep/i]) await pick(question, '3')
  await userEvent.click(screen.getByRole('button', { name: 'Save report' }))
  expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ pain: null, effort: 3 }))
})

it('the next-day question takes one tap, and can be skipped', async () => {
  const onAnswer = vi.fn()
  const check = { session_id: 's1', template_name: 'Gym A', date: '2027-01-04', ladder: 'Presses' }
  render(<PainCheckPanel check={check} onAnswer={onAnswer} />)
  await pick(/pain now/i, '0')
  await userEvent.click(screen.getByRole('button', { name: 'Skip' }))
  expect(onAnswer.mock.calls).toEqual([[0], [null]])
})
