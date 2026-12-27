import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api, errorText, unwrap } from '../api/client'
import { Alert, Button, Panel, PrimaryLink, TextArea } from '../ui/kit'
import { claudeLink, connectorPrompt, getConnected, getPrompt, pastePrompt } from './prompt'

/**
 * Hands one workout to Claude. The prompt is always copied as well, so if the app opens without
 * it, pasting is enough.
 */
export default function AnalyzePanel(subject: {
  sessionId: string
  workout: string
  startedAt: string
}) {
  const navigate = useNavigate()
  const [connected] = useState(getConnected)
  const [copied, setCopied] = useState<'yes' | 'failed' | null>(null)
  const analysis = useQuery({
    queryKey: ['analysis', subject.sessionId],
    queryFn: async () =>
      unwrap(
        await api.GET('/sessions/{session_id}/analysis', {
          params: { path: { session_id: subject.sessionId } },
        }),
      ).data,
    enabled: !connected,
    staleTime: 0,
  })

  let prompt: string | null = null
  if (connected) prompt = connectorPrompt(getPrompt(), subject)
  else if (analysis.data) prompt = pastePrompt(getPrompt(), subject, analysis.data)

  function copy(text: string) {
    // Not awaited: the link must open within the same tap.
    const write = navigator.clipboard?.writeText(text) ?? Promise.reject(new Error('no clipboard'))
    write.then(
      () => setCopied('yes'),
      () => setCopied('failed'),
    )
  }

  return (
    <Panel long title="Claude">
      <p>
        {connected
          ? 'Claude reads this workout and suggests your next targets here.'
          : 'Copies this workout. Paste it into Claude, then paste the answer back here.'}
      </p>
      {analysis.isError && !prompt && <Alert>{errorText(analysis.error)}</Alert>}
      {analysis.isLoading && <p>Preparing…</p>}
      {prompt && (
        <PrimaryLink href={claudeLink(connected ? prompt : undefined)} onClick={() => copy(prompt)}>
          Analyze with Claude
        </PrimaryLink>
      )}
      {copied === 'yes' && (
        <p>
          {connected ? 'Copied too, in case Claude opens empty.' : 'Copied. Paste it in Claude.'}
        </p>
      )}
      {copied === 'failed' && prompt && (
        <>
          <Alert>Could not copy. Select this text and copy it by hand:</Alert>
          <TextArea aria-label="Prompt" readOnly rows={4} value={prompt} />
        </>
      )}
      {!connected && (
        <Button onClick={() => navigate(`/history/${subject.sessionId}/answer`)}>
          Paste the answer
        </Button>
      )}
    </Panel>
  )
}
