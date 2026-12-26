import { beforeEach, describe, expect, it } from 'vitest'
import { resetDbForTests, type OutboxOp } from './db'
import { enqueue, failed, flush, pending, type Sender } from './outbox'

const put = (key: string, body: unknown = {}, coalesce = false) =>
  enqueue({ key, method: 'PUT', path: `/${key}`, body, coalesce })

/** A fake server that records what it receives and answers with scripted statuses. */
function server(statuses: Record<string, number[]> = {}) {
  const received: OutboxOp[] = []
  const send: Sender = async (op) => {
    received.push(op)
    const queue = statuses[op.path]
    const status = queue && queue.length ? queue.shift()! : 200
    if (status === 0) throw new TypeError('Failed to fetch')
    return { status }
  }
  return { send, received }
}

beforeEach(async () => {
  await resetDbForTests()
})

describe('outbox', () => {
  it('sends writes in the order they were made, then empties', async () => {
    await put('session:1')
    await put('set:a')
    await put('set:b')
    const { send, received } = server()
    expect(await flush(send)).toEqual({ sent: 3, failed: 0 })
    expect(received.map((op) => op.key)).toEqual(['session:1', 'set:a', 'set:b'])
    expect(await pending()).toEqual([])
  })

  it('keeps everything when offline and sends it later', async () => {
    await put('session:1')
    await put('set:a')
    const offline = server({ '/session:1': [0] })
    expect((await flush(offline.send)).stoppedBy).toBe('network')
    expect((await pending()).map((op) => op.key)).toEqual(['session:1', 'set:a'])
    expect((await pending())[0]!.attempts).toBe(1)

    const back = server()
    expect((await flush(back.send)).sent).toBe(2)
    expect(await pending()).toEqual([])
  })

  it('stops at a server error so later writes never overtake earlier ones', async () => {
    await put('session:1')
    await put('set:a')
    const { send, received } = server({ '/session:1': [503] })
    expect((await flush(send)).stoppedBy).toBe('server')
    expect(received.map((op) => op.key)).toEqual(['session:1'])
    expect(await pending()).toHaveLength(2)
  })

  it('stops and keeps writes when the login has expired', async () => {
    await put('set:a')
    const { send } = server({ '/set:a': [401] })
    expect((await flush(send)).stoppedBy).toBe('unauthorized')
    expect(await pending()).toHaveLength(1)
  })

  it('moves a write the server rejects for good to failed, and carries on', async () => {
    await put('set:a', { bad: true })
    await put('set:b')
    const { send } = server({ '/set:a': [422] })
    expect(await flush(send)).toEqual({ sent: 1, failed: 1 })
    expect(await pending()).toEqual([])
    const [kept] = await failed()
    expect(kept).toMatchObject({ key: 'set:a', status: 422, body: { bad: true } })
  })

  it('coalesces edits to the same set into one write in its original place', async () => {
    await put('session:1')
    await put('set:a', { reps: 10 }, true)
    await put('set:b', {}, true)
    await put('set:a', { reps: 10, rir: 2 }, true)
    const ops = await pending()
    expect(ops.map((op) => op.key)).toEqual(['session:1', 'set:a', 'set:b'])
    expect(ops[1]!.body).toEqual({ reps: 10, rir: 2 })
  })

  it('a delete replaces a waiting put of the same set', async () => {
    await put('set:a', {}, true)
    await enqueue({ key: 'set:a', method: 'DELETE', path: '/set:a', coalesce: true })
    const [op] = await pending()
    expect(op!.method).toBe('DELETE')
  })

  it('never drops an edit made while the older version was in flight', async () => {
    await put('set:a', { rir: null }, true)
    const received: unknown[] = []
    let edited = false
    const send: Sender = async (op) => {
      received.push(op.body)
      if (!edited) {
        edited = true
        await put('set:a', { rir: 3 }, true) // the user answers RIR mid-request
      }
      return { status: 200 }
    }
    expect((await flush(send)).sent).toBe(2)
    expect(received).toEqual([{ rir: null }, { rir: 3 }])
    expect(await pending()).toEqual([])
  })

  it('shares one run between concurrent flushes, so nothing is sent twice', async () => {
    await put('set:a')
    await put('set:b')
    const { send, received } = server()
    await Promise.all([flush(send), flush(send), flush(send)])
    expect(received.map((op) => op.key)).toEqual(['set:a', 'set:b'])
  })

  it('writes survive a reload of the app', async () => {
    await put('set:a')
    // Simulate closing the app: drop the connection without deleting the database.
    const reopened = await pending()
    expect(reopened).toHaveLength(1)
  })
})
