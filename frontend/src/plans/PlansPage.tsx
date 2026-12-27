import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { api, unwrap } from '../api/client'
import { Alert, BottomNav, Button, ListRow, SectionHeader } from '../ui/kit'
import ScreenHeader from '../ui/ScreenHeader'

export default function PlansPage() {
  const navigate = useNavigate()
  const programs = useQuery({
    queryKey: ['programs'],
    queryFn: async () => unwrap(await api.GET('/programs')),
  })
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
      <ScreenHeader title="Plans" />
      {programs.isPending && <p>Loading…</p>}
      {programs.isError && <Alert>Could not load your plans. Check the connection.</Alert>}
      {programs.data && (
        <section>
          <SectionHeader label="Training plans" count={programs.data.length} />
          {programs.data.map((p) => (
            <ListRow
              key={p.id}
              status={p.is_active ? 'current' : 'pending'}
              value={p.is_active ? 'Active' : `${p.weeks} weeks`}
              onClick={() => navigate(`/plans/${p.id}`)}
            >
              {p.name}
            </ListRow>
          ))}
        </section>
      )}
      <Button onClick={() => navigate('/plans/new')}>New plan</Button>
      <Button onClick={() => navigate('/plans/import')}>Import a plan file</Button>
      <Button onClick={() => navigate('/plans/exercises')}>Exercise library</Button>
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}
