import { sentence } from '../lib/text'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, errorText, unwrap } from '../api/client'
import { useSyncState } from '../offline/sync'
import { Alert, Choice, ListRow, PrimaryButton, SectionHeader } from '../ui/kit'
import { useActiveSession } from '../workout/store'
import { describePath } from './draft'

type Mode = 'update' | 'copy'
const VERBS = { create: 'new', update: 'changed', delete: 'removed', unchanged: '' } as const

/** Step 1, check and preview, then step 2, apply. Used for edits and for imported files. */
export default function PackageReview({
  pkg,
  mode: initialMode = 'update',
  chooseMode = false,
  onApplied,
}: {
  pkg: Record<string, unknown>
  mode?: Mode
  /** Let the user import as a copy when the plan already exists. */
  chooseMode?: boolean
  onApplied: (format: string | null) => void | Promise<void>
}) {
  const queryClient = useQueryClient()
  const active = useActiveSession()
  const { waiting } = useSyncState()
  const [mode, setMode] = useState<Mode>(initialMode)
  const [activate, setActivate] = useState<boolean | undefined>(undefined)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const query = { mode, activate }
  const check = useQuery({
    queryKey: ['validate', pkg, mode, activate],
    queryFn: async () =>
      unwrap(await api.POST('/packages/validate', { body: pkg, params: { query } })),
    staleTime: 0,
    gcTime: 0,
  })

  const report = check.data
  const preview = report?.preview
  // The gym screen works from the plan it started with, so the plan must not change under it.
  const blocked = active
    ? 'Finish or discard the workout in progress first.'
    : waiting > 0
      ? 'Waiting for your last sets to be saved first.'
      : null
  const shown = (preview?.changes ?? []).filter(
    (c) =>
      c.action === 'create' ||
      c.action === 'delete' ||
      (c.action === 'update' && (c.details?.length ?? 0) > 0),
  )

  async function apply() {
    setBusy(true)
    setError(null)
    try {
      unwrap(await api.POST('/packages/import', { body: pkg, params: { query } }))
      await onApplied(report?.format ?? null)
      await queryClient.invalidateQueries()
    } catch (e) {
      setError(errorText(e))
      setBusy(false)
      void check.refetch()
    }
  }

  if (check.isPending) return <p>Checking…</p>
  if (!report) return <Alert>Could not check the plan. Check the connection.</Alert>
  return (
    <>
      {report.errors.length > 0 && (
        <>
          <Alert>
            {report.errors.length === 1 ? 'One thing' : `${report.errors.length} things`} to fix
            before saving.
          </Alert>
          {report.errors.map((issue, i) => (
            <Issue key={i} pkg={pkg} issue={issue} />
          ))}
        </>
      )}
      {preview && (
        <>
          <p className="text-heading font-semibold">{preview.target_name}</p>
          {chooseMode && (preview.action === 'update' || mode === 'copy') && (
            <div className="grid grid-cols-2 gap-2">
              <Choice selected={mode === 'update'} onClick={() => setMode('update')}>
                Update it
              </Choice>
              <Choice selected={mode === 'copy'} onClick={() => setMode('copy')}>
                Add a copy
              </Choice>
            </div>
          )}
          <Choice
            selected={preview.will_activate}
            onClick={() => setActivate(!preview.will_activate)}
          >
            Use as the active plan
          </Choice>
          {(preview.clashes ?? []).map((note) => (
            <p key={note}>{note}</p>
          ))}
          <SectionHeader label="Changes" count={shown.length} />
          {shown.length === 0 && <p>Nothing in the plan changes.</p>}
          {shown.map((c) => (
            <div key={`${c.entity}:${c.key}`}>
              <ListRow status={c.action === 'delete' ? 'done' : 'pending'} value={VERBS[c.action]}>
                {sentence(c.entity)}: {c.name}
              </ListRow>
              {c.details?.map((d) => (
                <p key={d} className="pl-8">
                  {d}
                </p>
              ))}
            </div>
          ))}
        </>
      )}
      {report.warnings.length > 0 && (
        <>
          <SectionHeader label="Worth checking" count={report.warnings.length} />
          {report.warnings.map((issue, i) => (
            <Issue key={i} pkg={pkg} issue={issue} />
          ))}
        </>
      )}
      {error && <Alert>{error}</Alert>}
      {report.valid && blocked && <Alert>{blocked}</Alert>}
      {report.valid && (
        <PrimaryButton disabled={busy || blocked !== null} onClick={() => void apply()}>
          Save plan
        </PrimaryButton>
      )}
    </>
  )
}

function Issue({
  pkg,
  issue,
}: {
  pkg: unknown
  issue: { path: string; message: string; fix?: string | null }
}) {
  // Some rules are worded as the fix already.
  const plain = (text: string) => text.toLowerCase().replace(/\.$/, '')
  const same = plain(issue.fix ?? '') === plain(issue.message)
  return (
    <div className="frame p-3">
      <p className="text-signal">{describePath(pkg, issue.path)}</p>
      <p>{issue.message}</p>
      {issue.fix && !same && <p>{issue.fix}</p>}
    </div>
  )
}
