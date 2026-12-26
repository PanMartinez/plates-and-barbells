import { beforeEach, describe, expect, it } from 'vitest'
import { getDb, resetDbForTests } from '../offline/db'
import { pending } from '../offline/outbox'
import { item, plan } from './fixtures'
import { confirmSet, endSession, startSession, stopRest, toggleWarmup } from './state'
import { apply, begin, finish, resetStoreForTests, update } from './store'

const NOW = new Date('2027-01-04T17:00:00Z')
const draft = { weight: 40, reps: 10, seconds: null }

async function stored() {
  return (await getDb()).get('active', 'current')
}

beforeEach(async () => {
  await resetDbForTests()
  resetStoreForTests()
})

describe('active session store', () => {
  it('saves every change on the device and queues its writes', async () => {
    await begin(startSession(plan(), 'sess-1', NOW))
    await apply((s) => confirmSet(s, item(), 1, draft, 'set-1', NOW, 90))
    expect((await stored())!.sets).toHaveLength(1)
    expect((await pending()).map((op) => op.key)).toEqual(['session:sess-1', 'set:set-1'])
  })

  it('a late callback never overwrites a set logged a moment earlier', async () => {
    await begin(startSession(plan(), 'sess-1', NOW))
    // Both run "at once": the rest timer clearing itself, and the user confirming a set.
    await Promise.all([
      apply((s) => confirmSet(s, item(), 1, draft, 'set-1', NOW, 90)),
      update(stopRest),
      update((s) => toggleWarmup(s, 0)),
    ])
    const session = await stored()
    expect(session!.sets.map((s) => s.id)).toEqual(['set-1'])
    expect(session!.warmupDone).toEqual([0])
  })

  it('finishing queues the final write and clears the session from the device', async () => {
    await begin(startSession(plan(), 'sess-1', NOW))
    await finish((s) => endSession(s, 'completed', NOW))
    expect(await stored()).toBeUndefined()
    const ops = await pending()
    expect(ops.at(-1)).toMatchObject({ key: 'session:sess-1:end' })
    expect((ops.at(-1)!.body as { status: string }).status).toBe('completed')
  })

  it('changes after finishing are ignored', async () => {
    await begin(startSession(plan(), 'sess-1', NOW))
    await finish((s) => endSession(s, 'completed', NOW))
    await apply((s) => confirmSet(s, item(), 1, draft, 'late', NOW, 90))
    expect(await stored()).toBeUndefined()
    expect((await pending()).some((op) => op.key === 'set:late')).toBe(false)
  })
})
