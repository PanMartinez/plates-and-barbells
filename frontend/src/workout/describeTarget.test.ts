import { expect, it } from 'vitest'
import { exercise } from './fixtures'
import { describeTarget } from './state'

it('describes targets in plain words', () => {
  const row = exercise()
  const dip = exercise({ tracking: 'bodyweight_reps', loadable: true })
  const plank = exercise({ tracking: 'time' })
  expect(describeTarget({ sets: 3, weight: 62.5, reps: 8 }, row, 'kg')).toBe('3 × 8 at 62.5 kg')
  expect(describeTarget({ sets: 3, weight: 5, reps: 8 }, dip, 'kg')).toBe('3 × 8 +5 kg')
  expect(describeTarget({ sets: 3, weight: null, reps: 12 }, dip, 'kg')).toBe('3 × 12')
  expect(describeTarget({ sets: 2, weight: null, seconds: 35 }, plank, 'kg')).toBe('2 × 35 s')
})
