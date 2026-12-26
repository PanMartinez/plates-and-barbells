import { useEffect, useState } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { useWakeLock } from '../lib/wakeLock'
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
    <section className="rounded-2xl bg-neutral-900 p-4">
      <button type="button" onClick={() => setOpen(!open)} className="flex w-full justify-between">
        <h2 className="font-semibold">Warm-up</h2>
        <span className="text-sm text-neutral-400">
          {session.warmupDone.length}/{items.length}
        </span>
      </button>
      {open && (
        <ul className="mt-2 flex flex-col">
          {items.map((w, i) => {
            const done = session.warmupDone.includes(i)
            return (
              <li key={i}>
                <button
                  type="button"
                  onClick={() => {
                    void update((s) => toggleWarmup(s, i))
                    if (!done && session.warmupDone.length + 1 >= items.length) setOpen(false)
                  }}
                  className="flex h-12 w-full items-center gap-3 text-left"
                >
                  <span
                    className={`flex h-7 w-7 items-center justify-center rounded-md ring-1 ${
                      done ? 'bg-emerald-600 ring-emerald-600' : 'ring-neutral-600'
                    }`}
                  >
                    {done && '✓'}
                  </span>
                  <span className={done ? 'text-neutral-500 line-through' : ''}>{w.name}</span>
                  <span className="ml-auto text-sm text-neutral-500">{w.prescription}</span>
                </button>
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
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 p-3 pb-40">
      <header className="sticky top-0 z-10 -mx-3 flex items-center justify-between bg-neutral-950/95 px-4 py-3 backdrop-blur">
        <div>
          <h1 className="font-semibold leading-tight">{session.plan.template.name}</h1>
          <p className="text-xs text-neutral-400">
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

      <footer className="fixed inset-x-0 bottom-0 z-10 mx-auto flex max-w-md flex-col gap-2 bg-neutral-950/95 p-3 pb-safe backdrop-blur">
        <RestTimer session={session} />
        {confirming ? (
          <div className="flex flex-col gap-2 rounded-2xl bg-neutral-900 p-3">
            <p className="text-center text-neutral-300">
              {done < planned
                ? `${done} of ${planned} sets done. Finish anyway?`
                : 'Finish the workout?'}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setConfirming(false)}
                className="h-14 flex-1 rounded-xl bg-neutral-800"
              >
                Keep going
              </button>
              <button
                type="button"
                onClick={() => void complete()}
                className="h-14 flex-1 rounded-xl bg-emerald-500 font-semibold text-neutral-950"
              >
                Finish
              </button>
            </div>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setConfirming(true)}
            className={`rounded-2xl font-semibold ${session.rest ? 'h-11 text-sm' : 'h-14'} ${
              done >= planned
                ? 'bg-emerald-500 text-neutral-950'
                : 'bg-neutral-800 text-neutral-300'
            }`}
          >
            Finish workout
          </button>
        )}
      </footer>

      {swapItem && (
        <SwapSheet session={session} item={swapItem} onClose={() => setSwapping(null)} />
      )}
    </main>
  )
}
