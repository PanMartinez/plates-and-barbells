import { useEffect, useRef, useState } from 'react'
import { ringAlarm } from '../lib/alarm'
import { adjustRest, restRemaining, stopRest, type ActiveSession } from './state'
import { update } from './store'

function useNow(intervalMs: number): Date {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), intervalMs)
    return () => clearInterval(id)
  }, [intervalMs])
  return now
}

const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`

/** Counts down from the rest's end time, so it stays right across reloads and sleeps. */
export default function RestTimer({ session }: { session: ActiveSession }) {
  const now = useNow(250)
  const rest = session.rest
  const remaining = restRemaining(rest, now)
  const rang = useRef<string | null>(null)

  const over = rest !== null && remaining === 0
  useEffect(() => {
    if (!rest || !over || rang.current === rest.endsAt) return
    rang.current = rest.endsAt
    // Ring only when the end is witnessed, not when reopening the app long afterwards.
    if (Date.now() - new Date(rest.endsAt).getTime() < 5000) ringAlarm()
    const endsAt = rest.endsAt
    // Clear only this rest: a newer one started by the next set is left running.
    const id = setTimeout(
      () => void update((s) => (s.rest?.endsAt === endsAt ? stopRest(s) : s)),
      8000,
    )
    return () => clearTimeout(id)
  }, [over, rest])

  if (!rest) return null
  const total = (new Date(rest.endsAt).getTime() - new Date(rest.startedAt).getTime()) / 1000
  const progress = total > 0 ? 1 - remaining / total : 1

  return (
    <div
      className={`flex items-center gap-3 rounded-2xl p-3 ${over ? 'animate-pulse bg-amber-500 text-neutral-950' : 'bg-neutral-800'}`}
      role="timer"
      aria-live={over ? 'assertive' : 'off'}
    >
      <button
        type="button"
        onClick={() => void update((s) => adjustRest(s, -15, new Date()))}
        className="h-12 w-14 rounded-xl bg-black/20 font-semibold"
      >
        −15
      </button>
      <div className="flex flex-1 flex-col items-center">
        <span className="text-3xl font-semibold tabular-nums">
          {over ? 'Go' : clock(remaining)}
        </span>
        <div className="mt-1 h-1 w-full rounded bg-black/30">
          <div
            className="h-1 rounded bg-amber-400"
            style={{ width: `${Math.min(100, progress * 100)}%` }}
          />
        </div>
      </div>
      <button
        type="button"
        onClick={() => void update((s) => adjustRest(s, 15, new Date()))}
        className="h-12 w-14 rounded-xl bg-black/20 font-semibold"
      >
        +15
      </button>
      <button type="button" onClick={() => void update(stopRest)} className="h-12 px-2 text-sm">
        Skip
      </button>
    </div>
  )
}
