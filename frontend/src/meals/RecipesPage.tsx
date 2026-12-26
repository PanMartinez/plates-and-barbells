import { useState } from 'react'
import { useNavigate } from 'react-router'
import { Alert, BackLink, BottomNav, Button, Input, ListRow, PageTitle } from '../ui/kit'
import { useRecipes } from './library'

export default function RecipesPage() {
  const navigate = useNavigate()
  const recipes = useRecipes()
  const [search, setSearch] = useState('')
  const q = search.trim().toLowerCase()
  const shown = (recipes.data ?? []).filter(
    (r) =>
      r.name.toLowerCase().includes(q) ||
      r.ingredients.some((i) => i.name.toLowerCase().includes(q)),
  )
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pt-5">
      <BackLink to="/meals/plans">Meal plans</BackLink>
      <PageTitle>Recipes</PageTitle>
      <Button onClick={() => navigate('/meals/recipes/new')}>+ New recipe</Button>
      <Input
        aria-label="Search"
        placeholder="Name or ingredient"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />
      {recipes.isPending && <p>Loading…</p>}
      {recipes.isError && <Alert>Could not load your recipes. Check the connection.</Alert>}
      <div>
        {shown.map((r) => (
          <ListRow
            key={r.id}
            status="pending"
            value={`${Math.round(r.kcal)} kcal`}
            onClick={() => navigate(`/meals/recipes/${r.id}`)}
          >
            {r.name}
          </ListRow>
        ))}
      </div>
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}
