import { useState } from 'react'
import { useNavigate } from 'react-router'
import { Alert, BackLink, BottomNav, Button, Input, ListRow, PageTitle } from '../ui/kit'
import { useLibrary } from './library'

export default function ExercisesPage() {
  const navigate = useNavigate()
  const library = useLibrary()
  const [query, setQuery] = useState('')
  const q = query.trim().toLowerCase()
  const shown = (library.data ?? []).filter(
    (e) => e.name.toLowerCase().includes(q) || e.muscle_group.includes(q),
  )
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pt-5">
      <BackLink to="/plans">Plans</BackLink>
      <PageTitle>Exercises</PageTitle>
      <Button onClick={() => navigate('/plans/exercises/new')}>+ New exercise</Button>
      <Input
        aria-label="Search"
        placeholder="Search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      {library.isPending && <p>Loading…</p>}
      {library.isError && <Alert>Could not load the library. Check the connection.</Alert>}
      <div>
        {shown.map((e) => (
          <ListRow
            key={e.id}
            status="pending"
            value={e.muscle_group.replaceAll('_', ' ')}
            onClick={() => navigate(`/plans/exercises/${e.id}`)}
          >
            {e.name}
          </ListRow>
        ))}
      </div>
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}
