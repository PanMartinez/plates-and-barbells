import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { expect, it } from 'vitest'
import { NumberField } from './fields'
import Stepper from './Stepper'

function Weight({ decimal = true }: { decimal?: boolean }) {
  const [value, setValue] = useState<number | null>(40)
  return (
    <>
      <Stepper
        label="weight"
        decimal={decimal}
        value={value}
        onChange={setValue}
        onStep={(d) => setValue((value ?? 0) + d * 2.5)}
      />
      <output>{String(value)}</output>
    </>
  )
}

it.each(['27,5', '27.5'])('typing %s gives 27.5', async (typed) => {
  render(<Weight />)
  const input = screen.getByLabelText('weight')
  await userEvent.clear(input)
  await userEvent.type(input, typed)
  expect(screen.getByRole('status')).toHaveTextContent('27.5')
  await userEvent.click(screen.getByRole('button', { name: 'More weight' }))
  expect(input).toHaveValue('30')
})

it('whole numbers take no decimals or letters', async () => {
  render(<Weight decimal={false} />)
  const input = screen.getByLabelText('weight')
  await userEvent.clear(input)
  await userEvent.type(input, '1x2.')
  expect(input).toHaveValue('12')
})

it('a number field keeps its value while it is being retyped', async () => {
  function Sets() {
    const [sets, setSets] = useState(3)
    return (
      <>
        <NumberField label="Sets" min={1} max={20} value={sets} onChange={setSets} />
        <output>{sets}</output>
      </>
    )
  }
  render(<Sets />)
  const input = screen.getByLabelText('Sets')
  await userEvent.clear(input)
  expect(screen.getByRole('status')).toHaveTextContent('3')
  await userEvent.type(input, '12')
  expect(screen.getByRole('status')).toHaveTextContent('12')
})
