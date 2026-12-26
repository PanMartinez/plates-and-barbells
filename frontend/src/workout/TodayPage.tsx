import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { api, unwrap, type TodayOut, type WorkoutPlan } from '../api/client'
import { unlockAudio } from '../lib/alarm'
import { newId } from '../lib/id'
import { loadPlan, loadToday, saveLibrary, savePlan, saveToday } from '../offline/db'
import { enqueue } from '../offline/outbox'
import SyncBadge from '../ui/SyncBadge'
import { endSession, sessionPath, startSession } from './state'
import { begin, finish, useActiveSession } from './store'

type Template = TodayOut['templates'][number]

const WEEKDAYS: Record<string, string> = {
  mon: 'Monday',
  tue: 'Tuesday',
  wed: 'Wednesday',
  thu: 'Thursday',
  fri: 'Friday',
  sat: 'Saturday',
  sun: 'Sunday',
}

async function fetchToday(): Promise<TodayOut & { offline?: boolean }> {
  try {
    const today = unwrap(await api.GET('/today'))
    await saveToday(today)
    return today
  } catch (error) {
    const cached = await loadToday()
    if (cached) return { ...cached, offline: true }
    throw error
  }
}

async function fetchPlan(templateId: string): Promise<WorkoutPlan> {
  const plan = unwrap(
    await api.GET('/workouts/{template_id}/plan', {
      params: { path: { template_id: templateId } },
    }),
  )
  await savePlan(plan)
  return plan
}

/** Fresh plan when the network answers quickly, else the copy saved on the device. */
async function planForStart(templateId: string): Promise<WorkoutPlan | undefined> {
  const timeout = new Promise<undefined>((resolve) => setTimeout(() => resolve(undefined), 4000))
  try {
    const fresh = await Promise.race([fetchPlan(templateId), timeout])
    if (fresh) return fresh
  } catch {
    // offline: use the saved copy
  }
  return loadPlan(templateId)
}

export default function TodayPage() {
  const navigate = useNavigate()
  const active = useActiveSession()
  const today = useQuery({ queryKey: ['today'], queryFn: fetchToday })
  const [error, setError] = useState<string | null>(null)
  const [starting, setStarting] = useState(false)
  const [confirmDiscard, setConfirmDiscard] = useState(false)

  // Save every workout's plan and the exercise library on the device, for the gym.
  const templateIds = today.data?.offline ? [] : (today.data?.templates.map((t) => t.id) ?? [])
  const idsKey = templateIds.join(',')
  useEffect(() => {
    if (!idsKey) return
    for (const id of idsKey.split(',')) void fetchPlan(id).catch(() => undefined)
    void api
      .GET('/exercises')
      .then((r) => r.data && saveLibrary(r.data))
      .catch(() => undefined)
  }, [idsKey])

  async function start(template: Template) {
    unlockAudio()
    setStarting(true)
    setError(null)
    const plan = await planForStart(template.id)
    setStarting(false)
    if (!plan) {
      setError('This workout is not saved on the device yet. Open the app once with a connection.')
      return
    }
    await begin(startSession(plan, newId(), new Date()))
    navigate('/workout')
  }

  async function discard() {
    await finish((s) => endSession(s, 'abandoned', new Date()))
  }

  async function closeServerSession(id: string) {
    const session = unwrap(
      await api.GET('/sessions/{session_id}', { params: { path: { session_id: id } } }),
    )
    await enqueue({
      key: `session:${id}:end`,
      method: 'PUT',
      path: sessionPath(id),
      body: {
        template_id: session.template_id,
        started_at: session.started_at,
        ended_at: new Date().toISOString(),
        status: 'abandoned',
      },
    })
    await today.refetch()
  }

  const data = today.data
  const suggested = data?.suggested ?? null
  const others = (data?.templates ?? []).filter((t) => t.id !== suggested?.id)
  const strayServerSession =
    data?.in_progress_session_id && data.in_progress_session_id !== active?.sessionId
      ? data.in_progress_session_id
      : null

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-6 p-5 pb-safe">
      <header className="flex items-center justify-between">
        <div>
          <p className="text-sm text-neutral-400">
            {data?.date &&
              new Date(data.date + 'T12:00:00').toLocaleDateString(undefined, {
                weekday: 'long',
                day: 'numeric',
                month: 'long',
              })}
          </p>
          {data?.program && (
            <p className="text-sm text-neutral-500">
              {data.program.started
                ? `Week ${data.program.week} of ${data.program.weeks}`
                : 'Before the plan starts: practice week'}
              {data.program.is_deload && ' · Deload week'}
            </p>
          )}
        </div>
        <SyncBadge />
      </header>

      {today.isPending && <p className="text-neutral-500">Loading…</p>}
      {today.isError && <p className="text-red-400">Could not load today. Check the connection.</p>}
      {data?.offline && <p className="text-sm text-amber-400">Offline: showing the saved plan.</p>}
      {data && !data.program && (
        <p className="text-neutral-400">No active training plan. Import one to get started.</p>
      )}

      <div className="flex flex-1 flex-col justify-end gap-4">
        {active ? (
          <section className="flex flex-col gap-3">
            <p className="text-neutral-400">In progress</p>
            <h1 className="text-3xl font-semibold">{active.plan.template.name}</h1>
            <button
              onClick={() => navigate('/workout')}
              className="h-20 rounded-2xl bg-amber-500 text-2xl font-semibold text-neutral-950"
            >
              Resume
            </button>
            {confirmDiscard ? (
              <div className="flex gap-2">
                <button
                  onClick={() => setConfirmDiscard(false)}
                  className="h-12 flex-1 rounded-xl bg-neutral-800"
                >
                  Keep it
                </button>
                <button
                  onClick={() => {
                    setConfirmDiscard(false)
                    void discard()
                  }}
                  className="h-12 flex-1 rounded-xl text-red-400 ring-1 ring-red-900"
                >
                  Discard
                </button>
              </div>
            ) : (
              <button onClick={() => setConfirmDiscard(true)} className="h-12 text-neutral-500">
                Discard this session
              </button>
            )}
          </section>
        ) : suggested ? (
          <section className="flex flex-col gap-3">
            <p className="text-neutral-400">
              {data?.scheduled?.id === suggested.id ? 'Today' : 'Catch up'}
            </p>
            <h1 className="text-3xl font-semibold">{suggested.name}</h1>
            <button
              disabled={starting}
              onClick={() => start(suggested)}
              className="h-20 rounded-2xl bg-amber-500 text-2xl font-semibold text-neutral-950 disabled:opacity-60"
            >
              {starting ? 'Starting…' : 'Start'}
            </button>
          </section>
        ) : (
          data?.program && (
            <section className="flex flex-col gap-1">
              <h1 className="text-3xl font-semibold">Rest day</h1>
              {data.done_today.length > 0 && (
                <p className="text-neutral-400">
                  Done today: {data.done_today.map((t) => t.name).join(', ')}
                </p>
              )}
              {data.next_up && (
                <p className="text-neutral-400">
                  Next: {data.next_up.name}
                  {data.next_up.weekday && ` on ${WEEKDAYS[data.next_up.weekday]}`}
                </p>
              )}
            </section>
          )
        )}

        {error && <p className="text-red-400">{error}</p>}
        {strayServerSession && (
          <p className="text-sm text-neutral-400">
            A session started on another device is still open.{' '}
            <button
              className="text-amber-400 underline"
              onClick={() => closeServerSession(strayServerSession)}
            >
              Close it
            </button>
          </p>
        )}

        {!active && others.length > 0 && (
          <details className="rounded-xl bg-neutral-900 p-4">
            <summary className="cursor-pointer text-neutral-300">Start another workout</summary>
            <ul className="mt-3 flex flex-col gap-2">
              {others.map((t) => (
                <li key={t.id}>
                  <button
                    onClick={() => start(t)}
                    className="flex h-14 w-full items-center justify-between rounded-xl bg-neutral-800 px-4 text-left"
                  >
                    <span>{t.name}</span>
                    <span className="text-sm text-neutral-500">
                      {data?.catch_up.some((c) => c.id === t.id)
                        ? 'missed'
                        : t.weekday
                          ? WEEKDAYS[t.weekday]
                          : ''}
                      {t.optional && ' · optional'}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </details>
        )}
        <Link to="/settings" className="self-center text-sm text-neutral-600">
          Settings
        </Link>
      </div>
    </main>
  )
}
