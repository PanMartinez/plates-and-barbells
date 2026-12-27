import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Outlet, useOutletContext, useParams } from 'react-router'
import { api, unwrap, type ExerciseOut } from '../api/client'
import { clearDraft, loadDraft, saveDraft, type StoredDraft } from '../offline/db'
import { Alert, BackLink, BottomNav } from '../ui/kit'
import { emptyPlan, type Plan } from './draft'
import { useLibrary } from './library'

export type Editor = {
  programId: string
  isNew: boolean
  plan: Plan
  library: ExerciseOut[]
  dirty: boolean
  /** The saved plan changed elsewhere after this draft was started. */
  outdated: boolean
  change: (part: Partial<Plan>) => void
  discard: () => void
}

export const useEditor = () => useOutletContext<Editor>()

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

const today = () => {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10)
}

/** Loads a plan and any unfinished edit of it. The screens inside share one draft. */
export default function PlanEditor() {
  const { programId = 'new' } = useParams()
  const isNew = programId === 'new'
  const library = useLibrary()
  const loaded = useQuery({
    queryKey: ['package', programId],
    queryFn: async (): Promise<{ saved: Plan | null; draft: StoredDraft<Plan> | null }> => ({
      saved: isNew
        ? null
        : (unwrap(
            await api.GET('/programs/{program_id}/package', {
              params: { path: { program_id: programId } },
            }),
          ) as Plan),
      draft: await loadDraft<Plan>(programId),
    }),
    // Read once per visit: a refresh in the background must not disturb an edit.
    staleTime: Infinity,
    gcTime: 0,
  })

  if (!loaded.data || !library.data) {
    return (
      <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
        <BackLink to="/plans">Plans</BackLink>
        {loaded.isError || library.isError ? (
          <Alert>Could not load the plan. Check the connection.</Alert>
        ) : (
          <p>Loading…</p>
        )}
        <div className="flex-1" />
        <BottomNav />
      </main>
    )
  }
  return (
    <Editing
      key={programId}
      programId={programId}
      isNew={isNew}
      library={library.data}
      saved={loaded.data.saved}
      stored={loaded.data.draft}
    />
  )
}

function Editing({
  programId,
  isNew,
  library,
  saved,
  stored,
}: {
  programId: string
  isNew: boolean
  library: ExerciseOut[]
  saved: Plan | null
  stored: StoredDraft<Plan> | null
}) {
  const [original] = useState<Plan>(() => saved ?? emptyPlan(today()))
  const [plan, setPlan] = useState<Plan>(stored?.plan ?? original)
  const [base, setBase] = useState(stored ? stored.base : saved)

  const editor: Editor = {
    programId,
    isNew,
    plan,
    library,
    dirty: !same(plan, original),
    outdated: !same(base, saved),
    change(part) {
      const next = { ...plan, ...part }
      setPlan(next)
      void saveDraft(programId, { base, plan: next })
    },
    discard() {
      setPlan(original)
      setBase(saved)
      void clearDraft(programId)
    },
  }
  return <Outlet context={editor} />
}
