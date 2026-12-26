import { useQuery } from '@tanstack/react-query'
import { api, unwrap, type ExerciseOut } from '../api/client'
import type { Option } from '../ui/fields'
import type { Plan } from './draft'

export function useLibrary() {
  return useQuery({
    queryKey: ['exercises'],
    queryFn: async () => unwrap(await api.GET('/exercises')),
  })
}

/** Every exercise that can be picked: the library, plus any this plan still has of its own. */
export function exerciseOptions(library: ExerciseOut[], plan: Plan): Option[] {
  const known = new Set(library.map((e) => e.key))
  const extra = plan.exercises.filter((e) => !known.has(e.id))
  return [
    ...library.map((e) => ({ value: e.key, label: e.name, group: e.muscle_group })),
    ...extra.map((e) => ({ value: e.id, label: e.name, group: e.muscle_group })),
  ].sort((a, b) => a.group.localeCompare(b.group) || a.label.localeCompare(b.label))
}
