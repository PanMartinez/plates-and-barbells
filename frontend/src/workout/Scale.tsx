import { sentence } from '../lib/text'
import { Choice } from '../ui/kit'

/** A question answered with one tap. Nothing is preselected, so an answer is always a choice. */
export default function Scale<T extends string | number>({
  label,
  hint,
  hideLabel,
  options,
  value,
  onPick,
}: {
  label: string
  hint?: string
  /** When the question is already asked above. */
  hideLabel?: boolean
  options: readonly T[]
  value: T | null
  onPick: (value: T) => void
}) {
  const columns =
    options.length > 5 ? 'grid-cols-6' : options.length > 3 ? 'grid-cols-5' : 'grid-cols-3'
  return (
    <div className="flex flex-col gap-2" role="group" aria-label={label}>
      {!hideLabel && <p>{label}</p>}
      <div className={`grid gap-1.5 ${columns}`}>
        {options.map((option) => (
          <Choice key={option} compact selected={option === value} onClick={() => onPick(option)}>
            {typeof option === 'string' ? sentence(option) : option}
          </Choice>
        ))}
      </div>
      {hint && <p className="text-label text-soft">{hint}</p>}
    </div>
  )
}

export const PAIN = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10] as const
export const FIVE = [1, 2, 3, 4, 5] as const
