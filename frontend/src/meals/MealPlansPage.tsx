import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { api, unwrap } from '../api/client'
import { Alert, Button, ListRow, SectionHeader } from '../ui/kit'
import { MealsScreen } from './parts'

export default function MealPlansPage() {
  const navigate = useNavigate()
  const plans = useQuery({
    queryKey: ['meal-plans'],
    queryFn: async () => unwrap(await api.GET('/meal-plans')),
  })
  return (
    <MealsScreen title="Meal plans">
      {plans.isPending && <p>Loading…</p>}
      {plans.isError && <Alert>Could not load your meal plans. Check the connection.</Alert>}
      {plans.data && (
        <section>
          <SectionHeader label="Meal plans" count={plans.data.length} />
          {plans.data.map((p) => (
            <ListRow
              key={p.id}
              status={p.is_active ? 'current' : 'pending'}
              value={p.is_active ? 'active' : ''}
              onClick={() => navigate(`/meals/plans/${p.id}`)}
            >
              {p.name}
            </ListRow>
          ))}
        </section>
      )}
      <Button onClick={() => navigate('/meals/plans/new')}>+ New meal plan</Button>
      <Button onClick={() => navigate('/plans/import?meals')}>Import a plan file</Button>
      <Button onClick={() => navigate('/meals/recipes')}>Recipes</Button>
    </MealsScreen>
  )
}
