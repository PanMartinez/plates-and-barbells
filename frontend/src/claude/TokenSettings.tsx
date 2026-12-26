import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, errorText, unwrap, type TokenCreated } from '../api/client'
import { TextField } from '../ui/fields'
import { Alert, Button, Choice, ConfirmButton, SectionHeader } from '../ui/kit'

const day = (iso: string) => new Date(iso).toLocaleDateString()

/** Create and revoke access tokens. A token is shown once: the server keeps only its hash. */
export default function TokenSettings() {
  const queryClient = useQueryClient()
  const tokens = useQuery({
    queryKey: ['tokens'],
    queryFn: async () => unwrap(await api.GET('/tokens')),
  })
  const [name, setName] = useState('Claude')
  const [kind, setKind] = useState<'connector' | 'personal'>('connector')
  const [created, setCreated] = useState<TokenCreated | null>(null)
  const [copied, setCopied] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const live = tokens.data?.filter((t) => !t.revoked_at) ?? []

  async function run(change: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await change()
      await queryClient.invalidateQueries({ queryKey: ['tokens'] })
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="flex flex-col gap-3">
      <h2>
        <SectionHeader label="Access tokens" count={live.length} />
      </h2>
      {tokens.isError && <Alert>Could not load the tokens. Check the connection.</Alert>}
      {live.map((token) => (
        <div key={token.id} className="flex flex-col gap-2 border-2 border-fg p-3">
          <p>
            {token.name} · {token.kind === 'connector' ? 'Claude connector' : 'whole API'}
          </p>
          <p>
            <span className="normal-case">{token.display_prefix}…</span> · created{' '}
            {day(token.created_at)} ·{' '}
            {token.last_used_at ? `last used ${day(token.last_used_at)}` : 'never used'}
          </p>
          <ConfirmButton
            disabled={busy}
            question="Whatever uses this token stops working at once."
            confirm="Revoke"
            onConfirm={() =>
              void run(async () => {
                const { error: failed, response } = await api.DELETE('/tokens/{token_id}', {
                  params: { path: { token_id: token.id } },
                })
                if (!response.ok) unwrap({ error: failed ?? {}, response })
                if (created?.id === token.id) setCreated(null)
              })
            }
          >
            Revoke
          </ConfirmButton>
        </div>
      ))}

      {created && (
        <div className="flex flex-col gap-2 border-2 border-signal p-3">
          <p>Copy this token now. It is not shown again.</p>
          <p className="break-all normal-case select-all">{created.token}</p>
          <Button
            onClick={() =>
              void navigator.clipboard?.writeText(created.token).then(
                () => setCopied(true),
                () => undefined,
              )
            }
          >
            {copied ? 'Copied' : 'Copy'}
          </Button>
          <Button onClick={() => setCreated(null)}>Done</Button>
        </div>
      )}

      {!created && (
        <>
          <TextField label="New token's name" value={name} onChange={setName} />
          <div className="flex gap-2">
            <Choice selected={kind === 'connector'} onClick={() => setKind('connector')}>
              Claude connector
            </Choice>
            <Choice selected={kind === 'personal'} onClick={() => setKind('personal')}>
              Whole API
            </Choice>
          </div>
          <Button
            disabled={busy || !name.trim()}
            onClick={() =>
              void run(async () => {
                setCreated(unwrap(await api.POST('/tokens', { body: { name: name.trim(), kind } })))
                setCopied(false)
              })
            }
          >
            Create token
          </Button>
        </>
      )}
      {error && <Alert>{error}</Alert>}
    </section>
  )
}
