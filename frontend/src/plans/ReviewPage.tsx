import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { useNavigate } from 'react-router'
import { api, unwrap } from '../api/client'
import { clearDraft } from '../offline/db'
import { Alert, BackLink, BottomNav, PageTitle } from '../ui/kit'
import { finalize, slugify, uniqueKey } from './draft'
import PackageReview from './PackageReview'
import { useEditor } from './PlanEditor'

export default function ReviewPage() {
  const navigate = useNavigate()
  const { programId, isNew, plan, library } = useEditor()
  // A new plan gets an id of its own, so it can never overwrite an existing one.
  const programs = useQuery({
    queryKey: ['programs'],
    queryFn: async () => unwrap(await api.GET('/programs')),
    enabled: isNew,
  })
  const keys = programs.data?.map((p) => p.key)
  const pkg = useMemo(() => {
    const ready = finalize(plan, library)
    return isNew ? { ...ready, id: uniqueKey(slugify(plan.name), keys ?? []) } : ready
  }, [plan, library, isNew, keys])

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pt-5">
      <BackLink to={`/plans/${programId}`}>Keep editing</BackLink>
      <PageTitle>Review</PageTitle>
      {isNew && !keys ? (
        programs.isError ? (
          <Alert>Could not check the plan. Check the connection.</Alert>
        ) : (
          <p>Checking…</p>
        )
      ) : (
        <PackageReview
          pkg={pkg}
          mode={isNew ? 'copy' : 'update'}
          onApplied={async () => {
            await clearDraft(programId)
            navigate('/plans', { replace: true })
          }}
        />
      )}
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}
