import { useEffect, useState } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { useWakeLock } from '../lib/wakeLock'
import { Button, ListRow, PrimaryButton, SectionHeader } from '../ui/kit'
import SyncBadge from '../ui/SyncBadge'
import ExerciseCard from './ExerciseCard'
import RestTimer from './RestTimer'
import { doneCount, endSession, toggleWarmup, type ActiveSession } from './state'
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
        className="flex min-h-11 w-full items-center text-left"
      >
        <SectionHeader label="Warm-up" count={`${session.warmupDone.length}/${items.length}`} />
      </button>
      {open && (
        <ul>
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
  const [confirming, setConfirming] = useState(false)
  const elapsed = useElapsed(session?.startedAt)
  useWakeLock(Boolean(session))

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
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pb-56">
      <header className="sticky top-0 z-10 -mx-5 flex items-center justify-between gap-3 bg-bg px-5 py-3">
        <div>
          <h1 className="text-secondary">{session.plan.template.name}</h1>
          <p>
            {elapsed} · {done}/{planned} sets
            {session.plan.program.is_deload && ' · deload week'}
          </p>
        </div>
        <SyncBadge />
      </header>

      <Warmup session={session} />
      {session.plan.items.map((item) => (
        <ExerciseCard
          key={item.item_id}
          session={session}
          item={item}
          onSwap={() => setSwapping(item.item_id)}
        />
      ))}

      <footer className="fixed inset-x-0 bottom-0 z-10 mx-auto flex max-w-md flex-col gap-3 bg-bg px-5 pt-3 pb-safe">
        <RestTimer session={session} />
        {confirming ? (
          <>
            <p className="text-center">
              {done < planned
                ? `${done} of ${planned} sets done. Finish anyway?`
                : 'Finish the workout?'}
            </p>
            <div className="flex gap-2">
              <Button onClick={() => setConfirming(false)}>Keep going</Button>
              <PrimaryButton stripe={false} onClick={() => void complete()}>
                Finish
              </PrimaryButton>
            </div>
          </>
        ) : done >= planned ? (
          <PrimaryButton onClick={() => setConfirming(true)}>Finish workout</PrimaryButton>
        ) : (
          <Button onClick={() => setConfirming(true)}>Finish workout</Button>
        )}
      </footer>

      {swapItem && (
        <SwapSheet session={session} item={swapItem} onClose={() => setSwapping(null)} />
      )}
    </main>
  )
}
