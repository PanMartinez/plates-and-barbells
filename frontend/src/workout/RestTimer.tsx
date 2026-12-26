import { useEffect, useRef, useState } from 'react'
import { ringAlarm } from '../lib/alarm'
import { Button, HeroStat, ProgressBar } from '../ui/kit'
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
      className="flex items-center gap-2 border-2 border-fg p-2"
      role="timer"
      aria-live={over ? 'assertive' : 'off'}
    >
      <Button fit onClick={() => void update((s) => adjustRest(s, -15, new Date()))}>
        −15
      </Button>
      <div className="flex min-w-0 flex-1 flex-col items-center">
        {over ? (
          <span className="w-full bg-signal text-center text-hero text-on-signal">Go</span>
        ) : (
          <HeroStat value={clock(remaining)} />
        )}
        <div className="w-full">
          <ProgressBar label="Rest" value={Math.round(total - remaining)} max={Math.round(total)} />
        </div>
      </div>
      <Button fit onClick={() => void update((s) => adjustRest(s, 15, new Date()))}>
        +15
      </Button>
      <Button fit onClick={() => void update(stopRest)}>
        Skip
      </Button>
    </div>
  )
}
