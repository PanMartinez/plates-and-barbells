import { useEffect, useRef, useState } from 'react'
import { ringAlarm } from '../lib/alarm'
import { Button, ProgressBar } from '../ui/kit'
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

  return (
    <div
      className="fixed inset-x-0 bottom-0 z-10 mx-auto flex max-w-md flex-col gap-2 border-t border-line bg-bg px-4 pt-3 pb-safe"
      role="timer"
      aria-live={over ? 'assertive' : 'off'}
    >
      <div className="flex items-center gap-1.5">
        <span className="max-[359px]:sr-only">Rest</span>
        <span className="min-w-0 flex-1 text-center">
          {over ? (
            <span className="bg-signal px-4 font-display text-hero text-on-signal">Go</span>
          ) : (
            <span className="glow font-display text-hero text-signal">{clock(remaining)}</span>
          )}
        </span>
        <Button
          fit
          aria-label="15 seconds less"
          onClick={() => void update((s) => adjustRest(s, -15, new Date()))}
        >
          −15
        </Button>
        <Button
          fit
          aria-label="15 seconds more"
          onClick={() => void update((s) => adjustRest(s, 15, new Date()))}
        >
          +15
        </Button>
        <Button fit onClick={() => void update(stopRest)}>
          Skip
        </Button>
      </div>
      <ProgressBar label="Rest" value={Math.round(total - remaining)} max={Math.round(total)} />
    </div>
  )
}
