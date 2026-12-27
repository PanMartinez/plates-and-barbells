import { useEffect, useRef, useState } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { useWakeLock } from '../lib/wakeLock'
import { Button, ListRow, PrimaryButton } from '../ui/kit'
import SyncStatus from '../ui/SyncStatus'
import ExerciseCard, { ExerciseLine } from './ExerciseCard'
import RestTimer from './RestTimer'
import { currentItemId, doneCount, endSession, toggleWarmup, type ActiveSession } from './state'
import { finish, update, useActiveSession } from './store'
import SwapSheet from './SwapSheet'

function useElapsed(startedAt: string | undefined): string {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 15_000)
    return () => clearInterval(id)
  }, [])
  if (!startedAt) return ''
  const minutes = Math.max(0, Math.floor((now - new Date(startedAt).getTime()) / 60_000))
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`
}

function Warmup({ session }: { session: ActiveSession }) {
  const items = session.plan.warmup
  const allDone = items.length > 0 && session.warmupDone.length >= items.length
  const [open, setOpen] = useState(!allDone)
  if (items.length === 0) return null
  return (
    <section>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="flex min-h-12 w-full items-center justify-between gap-3 px-3 text-left"
      >
        <span>Warm-up</span>
        <span className="text-label text-soft">
          {session.warmupDone.length} of {items.length} done
        </span>
      </button>
      {open && (
        <ul className="px-3">
          {items.map((w, i) => {
            const done = session.warmupDone.includes(i)
            return (
              <li key={i}>
                <ListRow
                  status={done ? 'done' : 'pending'}
                  value={w.prescription}
                  onClick={() => {
                    void update((s) => toggleWarmup(s, i))
                    if (!done && session.warmupDone.length + 1 >= items.length) setOpen(false)
                  }}
                >
                  {w.name}
                </ListRow>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

export default function WorkoutPage() {
  const navigate = useNavigate()
  const session = useActiveSession()
  const [swapping, setSwapping] = useState<string | null>(null)
  /** An exercise the user opened. Otherwise the workout decides. */
  const [chosen, setChosen] = useState<string | null>(null)
  const [confirming, setConfirming] = useState(false)
  const elapsed = useElapsed(session?.startedAt)
  useWakeLock(Boolean(session))

  const openId = chosen ?? (session ? currentItemId(session) : null)
  const openRef = useRef<HTMLDivElement>(null)
  const shownId = useRef<string | null>(null)
  useEffect(() => {
    // The lines above change height when another exercise opens, so bring the new one into view.
    // Not on the first one: the warm-up is above it.
    if (shownId.current !== null && openId !== null && shownId.current !== openId) {
      openRef.current?.focus({ preventScroll: true })
      openRef.current?.scrollIntoView?.({ block: 'start' })
    }
    if (openId !== null) shownId.current = openId
  }, [openId])

  if (session === undefined) return null
  if (session === null) return <Navigate to="/" replace />

  const { done, planned } = doneCount(session)
  const swapItem = session.plan.items.find((i) => i.item_id === swapping)

  async function complete() {
    const snapshot = session!
    await finish((s) => endSession(s, 'completed', new Date()))
    navigate(`/done/${snapshot.sessionId}`, { replace: true, state: { session: snapshot } })
  }

  return (
    <main
      className={`mx-auto flex min-h-dvh max-w-md flex-col gap-2 px-4 ${session.rest ? 'pb-36' : 'pb-safe'}`}
    >
      <header className="sticky top-0 z-10 -mx-4 flex items-center justify-between gap-3 bg-bg px-4 py-3">
        <div className="min-w-0">
          <h1 className="text-heading font-semibold break-words">{session.plan.template.name}</h1>
          <p className="text-label text-soft">
            {done} of {planned} sets done, {elapsed}
            {session.plan.program.is_deload && ', deload week'}
          </p>
          <SyncStatus />
        </div>
        <Button fit onClick={() => navigate('/')}>
          Close
        </Button>
      </header>

      <Warmup session={session} />
      {session.plan.items.map((item, i) =>
        item.item_id === openId ? (
          <div key={item.item_id} ref={openRef} tabIndex={-1} className="scroll-mt-30 outline-none">
            <ExerciseCard
              session={session}
              item={item}
              onSwap={() => setSwapping(item.item_id)}
              onFinished={() => setChosen(null)}
            />
          </div>
        ) : (
          <ExerciseLine
            key={item.item_id}
            session={session}
            item={item}
            position={i + 1}
            onOpen={() => setChosen(item.item_id)}
          />
        ),
      )}

      <div className="flex flex-col gap-3 pt-4">
        {confirming ? (
          <div className="frame-signal flex flex-col gap-3 p-3.5">
            <p className="text-long">
              {done < planned
                ? `${done} of ${planned} sets done. Finish anyway?`
                : 'Finish the workout?'}
            </p>
            <div className="flex gap-2">
              <Button onClick={() => setConfirming(false)}>Keep going</Button>
              <PrimaryButton onClick={() => void complete()}>Finish</PrimaryButton>
            </div>
          </div>
        ) : done >= planned ? (
          <PrimaryButton onClick={() => setConfirming(true)}>Finish workout</PrimaryButton>
        ) : (
          <Button onClick={() => setConfirming(true)}>Finish workout</Button>
        )}
      </div>

      <RestTimer session={session} />

      {swapItem && (
        <SwapSheet session={session} item={swapItem} onClose={() => setSwapping(null)} />
      )}
    </main>
  )
}
