import { useQuery } from '@tanstack/react-query'
import { api, unwrap } from '../api/client'

export function useRecipes() {
  return useQuery({
    queryKey: ['recipes'],
    queryFn: async () => unwrap(await api.GET('/recipes')),
  })
}
