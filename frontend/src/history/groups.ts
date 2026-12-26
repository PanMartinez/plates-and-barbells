import type { SessionOut, SetOut } from '../api/client'

export type SetGroup = { key: string; exerciseId: string; sets: SetOut[] }

/** Sets of one slot and exercise together, in the order they were done. */
export function groupSets(session: SessionOut): SetGroup[] {
  const groups = new Map<string, SetGroup>()
  const order = [...session.sets].sort((a, b) => a.performed_at.localeCompare(b.performed_at))
  for (const set of order) {
    const key = `${set.template_item_id ?? ''}:${set.exercise_id}`
    const group = groups.get(key) ?? { key, exerciseId: set.exercise_id, sets: [] }
    group.sets.push(set)
    groups.set(key, group)
  }
  for (const group of groups.values()) group.sets.sort((a, b) => a.set_number - b.set_number)
  return [...groups.values()]
}
