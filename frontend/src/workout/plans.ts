import { api, unwrap, type WorkoutPlan } from '../api/client'
import { savePlan } from '../offline/db'

/** Load a workout's plan with its current targets, and keep a copy for the gym. */
export async function fetchPlan(templateId: string): Promise<WorkoutPlan> {
  const plan = unwrap(
    await api.GET('/workouts/{template_id}/plan', {
      params: { path: { template_id: templateId } },
    }),
  )
  await savePlan(plan)
  return plan
}
