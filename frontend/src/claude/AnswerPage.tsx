import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { api, errorText, unwrap, type AiTargetsCheck } from '../api/client'
import { TextField } from '../ui/fields'
import { Alert, BackLink, BottomNav, Button, PageTitle, Panel, PrimaryButton } from '../ui/kit'
import { describeTarget } from '../workout/state'
import { findAnswer } from './prompt'

/** Paste what Claude answered, see what it changes, then apply it. */
export default function AnswerPage() {
  const { sessionId = '' } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [text, setText] = useState('')
  const [answer, setAnswer] = useState<Record<string, unknown> | null>(null)
  const [check, setCheck] = useState<AiTargetsCheck | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const params = { params: { path: { session_id: sessionId } } }

  async function run(step: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await step()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  function read() {
    const found = findAnswer(text)
    if (!found) {
      setError('No targets found. Copy the whole answer, including the JSON block at the end.')
      return
    }
    void run(async () => {
      const result = unwrap(
        await api.POST('/sessions/{session_id}/ai-targets/check', { ...params, body: found }),
      )
      setAnswer(found)
      setCheck(result)
    })
  }

  const apply = () =>
    run(async () => {
      const { error: failed, response } = await api.POST('/sessions/{session_id}/ai-targets', {
        ...params,
        body: answer!,
      })
      if (!response.ok) unwrap({ error: failed ?? {}, response })
      await queryClient.invalidateQueries()
      navigate(`/targets/${check!.template!.id}`, { replace: true })
    })

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
      <BackLink to={`/history/${sessionId}`}>Workout</BackLink>
      <PageTitle>Answer</PageTitle>
      {!check ? (
        <>
          <p>Paste Claude's whole answer. You see the changes before anything is saved.</p>
          <TextField label="Answer" multiline rows={8} value={text} onChange={setText} />
          {error && <Alert>{error}</Alert>}
          <PrimaryButton disabled={busy || !text.trim()} onClick={read}>
            Check
          </PrimaryButton>
        </>
      ) : (
        <>
          {check.errors.length > 0 && (
            <>
              <Alert>
                These targets cannot be used. Send this to Claude and ask it to fix them:
              </Alert>
              {check.errors.map((e, i) => (
                <p key={i} className="break-words">
                  {e.path}: {e.message} {e.fix}
                </p>
              ))}
            </>
          )}
          {check.valid && <h2 className="text-heading font-semibold">{check.template?.name}</h2>}
          {check.valid &&
            check.changes!.map((c) => (
              <Panel key={c.item_id} long title={c.current_exercise.name}>
                <p>
                  Now:{' '}
                  {c.current
                    ? describeTarget(c.current, c.current_exercise, check.units!)
                    : 'no target yet'}
                </p>
                <p className="font-display text-number text-signal">
                  New: {describeTarget(c.new, c.new_exercise, check.units!)}
                </p>
                {c.new_exercise.id !== c.current_exercise.id && (
                  <p>Next time only, instead: {c.new_exercise.name}</p>
                )}
                <p>{c.new.reason}</p>
              </Panel>
            ))}
          {check.valid && check.note && (
            <Panel long title="Note">
              <p className="break-words whitespace-pre-wrap">{check.note}</p>
            </Panel>
          )}
          {error && <Alert>{error}</Alert>}
          <Button
            onClick={() => {
              setCheck(null)
              setError(null)
            }}
          >
            Change the answer
          </Button>
          {check.valid && (
            <PrimaryButton disabled={busy} onClick={() => void apply()}>
              Use these targets
            </PrimaryButton>
          )}
        </>
      )}
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}
