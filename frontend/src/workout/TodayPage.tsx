import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { api, unwrap, type TodayOut, type WorkoutPlan } from '../api/client'
import { unlockAudio } from '../lib/alarm'
import { newId } from '../lib/id'
import { WEEKDAYS } from '../lib/weekdays'
import { loadPlan, loadToday, saveLibrary, saveToday } from '../offline/db'
import { enqueue, pending } from '../offline/outbox'
import {
  Alert,
  BottomNav,
  Button,
  HeaderTag,
  HeroStat,
  ListRow,
  PageTitle,
  Panel,
  PrimaryButton,
  ProgressBar,
  SectionHeader,
} from '../ui/kit'
import SyncBadge from '../ui/SyncBadge'
import PainCheckPanel from './PainCheckPanel'
import { fetchPlan } from './plans'
import { painNextDayWrite } from './report'
import { endSession, sessionPath, startSession } from './state'
import { begin, finish, useActiveSession } from './store'

type Template = TodayOut['templates'][number]

async function fetchToday(): Promise<TodayOut & { offline?: boolean }> {
  try {
    const today = unwrap(await api.GET('/today'))
    // An answer still waiting to be sent counts: do not ask again.
    const answer = today.pain_check && painNextDayWrite(today.pain_check.session_id, null).key
    if (answer && (await pending()).some((op) => op.key === answer)) today.pain_check = null
    await saveToday(today)
    return today
  } catch (error) {
    const cached = await loadToday()
    if (cached) return { ...cached, offline: true }
    throw error
  }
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
  const queryClient = useQueryClient()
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
    // Ask the browser not to clear sets that are still waiting to be sent.
    void navigator.storage?.persist?.().catch(() => undefined)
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

  async function answerPain(sessionId: string, pain: number | null) {
    await enqueue(painNextDayWrite(sessionId, pain))
    if (!today.data) return
    const answered = { ...today.data, pain_check: null }
    queryClient.setQueryData(['today'], answered)
    await saveToday(answered)
  }

  const data = today.data
  const suggested = data?.suggested ?? null
  const others = (data?.templates ?? []).filter((t) => t.id !== suggested?.id)
  const strayServerSession =
    data?.in_progress_session_id && data.in_progress_session_id !== active?.sessionId
      ? data.in_progress_session_id
      : null

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pt-5">
      <header className="flex items-center justify-between gap-3">
        <HeaderTag />
        <SyncBadge settings />
      </header>
      <div>
        <PageTitle>Today</PageTitle>
        <p>
          {data?.date &&
            new Date(data.date + 'T12:00:00').toLocaleDateString(undefined, {
              weekday: 'long',
              day: 'numeric',
              month: 'long',
            })}
        </p>
      </div>

      {today.isPending && <p>Loading…</p>}
      {today.isError && <Alert>Could not load today. Check the connection.</Alert>}
      {data?.offline && <p className="text-signal">Offline: showing the saved plan.</p>}
      {data && !data.program && (
        <>
          <p>No active training plan. Create or import one to get started.</p>
          <Button onClick={() => navigate('/plans')}>Plans</Button>
        </>
      )}

      {data?.pain_check && (
        <PainCheckPanel
          check={data.pain_check}
          onAnswer={(pain) => void answerPain(data.pain_check!.session_id, pain)}
        />
      )}

      {data?.program && (
        <Panel label={data.program.is_deload ? 'Program week · Deload' : 'Program week'}>
          {data.program.started ? (
            <>
              <HeroStat value={data.program.week} unit={`of ${data.program.weeks}`} />
              <ProgressBar
                label="Weeks completed"
                value={data.program.week - 1}
                max={data.program.weeks}
              />
            </>
          ) : (
            <p>Before the plan starts: practice week</p>
          )}
        </Panel>
      )}

      <div className="flex flex-1 flex-col justify-end gap-3">
        {active ? (
          <>
            <Panel label="In progress">
              <h2 className="text-secondary text-signal">{active.plan.template.name}</h2>
            </Panel>
            <PrimaryButton onClick={() => navigate('/workout')}>Resume</PrimaryButton>
            {confirmDiscard ? (
              <div className="flex gap-2">
                <Button onClick={() => setConfirmDiscard(false)}>Keep it</Button>
                <Button
                  onClick={() => {
                    setConfirmDiscard(false)
                    void discard()
                  }}
                >
                  Discard
                </Button>
              </div>
            ) : (
              <Button onClick={() => setConfirmDiscard(true)}>Discard this session</Button>
            )}
          </>
        ) : suggested ? (
          <>
            <Panel label={data?.scheduled?.id === suggested.id ? 'Workout' : 'Catch up'}>
              <h2 className="text-secondary text-signal">{suggested.name}</h2>
            </Panel>
            <PrimaryButton disabled={starting} onClick={() => start(suggested)}>
              {starting ? 'Starting…' : 'Start'}
            </PrimaryButton>
          </>
        ) : (
          data?.program && (
            <Panel label="Workout">
              <h2 className="text-secondary">Rest day</h2>
              {data.done_today.length > 0 && (
                <p>Done today: {data.done_today.map((t) => t.name).join(', ')}</p>
              )}
              {data.next_up && (
                <p>
                  Next: {data.next_up.name}
                  {data.next_up.weekday && ` on ${WEEKDAYS[data.next_up.weekday]}`}
                </p>
              )}
            </Panel>
          )
        )}

        {error && <Alert>{error}</Alert>}
        {strayServerSession && (
          <div className="flex flex-col gap-2">
            <p>A session started on another device is still open.</p>
            <Button onClick={() => closeServerSession(strayServerSession)}>Close it</Button>
          </div>
        )}

        {!active && (data?.reviews?.length ?? 0) > 0 && (
          <div>
            <SectionHeader label="New targets" />
            {data!.reviews!.map(({ template, proposed }) => (
              <ListRow
                key={template.id}
                status="pending"
                value={`${proposed} to accept`}
                onClick={() => navigate(`/targets/${template.id}`)}
              >
                {template.name}
              </ListRow>
            ))}
          </div>
        )}

        {!active && others.length > 0 && (
          <details>
            <summary className="flex min-h-11 cursor-pointer items-center">
              <SectionHeader label="Start another workout" count={others.length} />
            </summary>
            <ul>
              {others.map((t) => (
                <li key={t.id}>
                  <ListRow
                    status={data?.done_today.some((d) => d.id === t.id) ? 'done' : 'pending'}
                    onClick={() => start(t)}
                    value={
                      <>
                        {data?.catch_up.some((c) => c.id === t.id)
                          ? 'missed'
                          : t.weekday
                            ? WEEKDAYS[t.weekday]
                            : ''}
                        {t.optional && ' · optional'}
                      </>
                    }
                  >
                    {t.name}
                  </ListRow>
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
      <BottomNav />
    </main>
  )
}
