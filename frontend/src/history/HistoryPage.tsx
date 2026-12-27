import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api, unwrap } from '../api/client'
import { useSyncState } from '../offline/sync'
import { Alert, BottomNav, Button, ListRow } from '../ui/kit'
import ScreenHeader from '../ui/ScreenHeader'

const PAGE = 50
const STATUS = { completed: 'done', in_progress: 'current', abandoned: 'pending' } as const

export default function HistoryPage() {
  const navigate = useNavigate()
  const { waiting } = useSyncState()
  const [limit, setLimit] = useState(PAGE)
  const sessions = useQuery({
    queryKey: ['sessions', limit, waiting === 0],
    queryFn: async () => unwrap(await api.GET('/sessions', { params: { query: { limit } } })),
    placeholderData: keepPreviousData,
  })
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
      <ScreenHeader title="History" />
      <Button onClick={() => navigate('/pains')}>Pains and injuries</Button>
      {waiting > 0 && <p className="text-signal">{waiting} writes are still on their way.</p>}
      {sessions.isPending && <p>Loading…</p>}
      {sessions.isError && <Alert>Could not load your workouts. Check the connection.</Alert>}
      {sessions.data?.length === 0 && <p>No workouts yet.</p>}
      <div>
        {sessions.data?.map((s) => (
          <ListRow
            key={s.id}
            bright
            status={STATUS[s.status]}
            value={`${s.set_count} sets`}
            onClick={() => navigate(`/history/${s.id}`)}
          >
            {new Date(s.started_at).toLocaleDateString(undefined, {
              weekday: 'short',
              day: 'numeric',
              month: 'short',
              year: 'numeric',
            })}
            <span className="block text-label text-soft">
              {s.template_name}
              {s.status === 'abandoned' && ', not counted'}
            </span>
          </ListRow>
        ))}
      </div>
      {sessions.data?.length === limit && (
        <Button onClick={() => setLimit(limit + PAGE)}>Show more</Button>
      )}
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}
