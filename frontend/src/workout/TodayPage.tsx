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
  ConfirmButton,
  HeroStat,
  ListRow,
  Panel,
  PrimaryButton,
  ProgressBar,
  SectionHeader,
} from '../ui/kit'
import ScreenHeader from '../ui/ScreenHeader'
import { usePains } from '../pains/store'
import PainCheckPanel from './PainCheckPanel'
import { fetchPlan } from './plans'
import { painNextDayWrite } from './report'
import { doneCount, endSession, sessionPath, startSession } from './state'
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
  const { open: openPains } = usePains()
  const [starting, setStarting] = useState(false)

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
  const progress = active ? doneCount(active) : null
  const suggested = data?.suggested ?? null
  const others = (data?.templates ?? []).filter((t) => t.id !== suggested?.id)
  const strayServerSession =
    data?.in_progress_session_id && data.in_progress_session_id !== active?.sessionId
      ? data.in_progress_session_id
      : null

  const program = data?.program
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
      <ScreenHeader title="Today" />
      <p>
        {data?.date &&
          new Date(data.date + 'T12:00:00').toLocaleDateString(undefined, {
            weekday: 'long',
            day: 'numeric',
            month: 'long',
          })}
        {program?.started && `, week ${program.week} of ${program.weeks}`}
      </p>

      {today.isPending && <p>Loading…</p>}
      {today.isError && <Alert>Could not load today. Check the connection.</Alert>}
      {data?.offline && <p className="text-signal">Offline: showing the saved plan.</p>}
      {data && !program && (
        <>
          <p>No active training plan. Create or import one to get started.</p>
          <Button onClick={() => navigate('/plans')}>Plans</Button>
        </>
      )}

      {active ? (
        <Panel strong title={active.plan.template.name}>
          <p className="text-label text-soft">
            In progress: {progress!.done} of {progress!.planned} sets done
          </p>
          <PrimaryButton onClick={() => navigate('/workout')}>Continue workout</PrimaryButton>
          <ConfirmButton
            question="Discard this workout? Its sets will not count."
            confirm="Discard"
            onConfirm={() => void discard()}
          >
            Discard
          </ConfirmButton>
        </Panel>
      ) : suggested ? (
        <Panel strong title={suggested.name}>
          <p className="text-label text-soft">
            {data?.scheduled?.id === suggested.id
              ? 'Planned for today'
              : 'Missed earlier this week'}
          </p>
          <PrimaryButton disabled={starting} onClick={() => start(suggested)}>
            {starting ? 'Starting…' : 'Start workout'}
          </PrimaryButton>
        </Panel>
      ) : (
        program && (
          <Panel strong title="Rest day">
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
        <Panel long>
          <p>A workout started on another device is still open.</p>
          <Button onClick={() => closeServerSession(strayServerSession)}>Close it</Button>
        </Panel>
      )}

      {data?.pain_check && (
        <PainCheckPanel
          check={data.pain_check}
          onAnswer={(pain) => void answerPain(data.pain_check!.session_id, pain)}
        />
      )}

      {!active &&
        data?.reviews?.map(({ template, proposed }) => (
          <button
            key={template.id}
            type="button"
            onClick={() => navigate(`/targets/${template.id}`)}
            className="frame flex min-h-16 w-full items-center justify-between gap-3 bg-bg p-3.5 text-left"
          >
            <span className="min-w-0">
              <span className="block font-semibold">New targets</span>
              <span className="block text-label text-soft">{template.name}</span>
            </span>
            <span className="shrink-0">{proposed} to review</span>
          </button>
        ))}

      {program && (
        <Panel label={program.is_deload ? 'Program, deload week' : 'Program'}>
          {program.started ? (
            <>
              <HeroStat value={program.week} unit={`of ${program.weeks} weeks`} />
              <ProgressBar label="Weeks completed" value={program.week - 1} max={program.weeks} />
            </>
          ) : (
            <p>Before the plan starts: practice week</p>
          )}
        </Panel>
      )}

      <ListRow
        value={openPains.length > 0 ? `${openPains.length} open` : 'Log one'}
        onClick={() => navigate('/pains')}
      >
        Pains and injuries
      </ListRow>

      {!active && others.length > 0 && (
        <details>
          <summary className="flex min-h-12 cursor-pointer items-center">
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
                        ? 'Missed'
                        : t.weekday
                          ? WEEKDAYS[t.weekday]
                          : ''}
                      {t.optional && ', optional'}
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
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}
