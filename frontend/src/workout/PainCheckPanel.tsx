import type { PainCheck } from '../api/client'
import { Button, Panel } from '../ui/kit'
import Scale, { PAIN } from './Scale'

/** The one question asked on a later day about the last session. One tap answers it. */
export default function PainCheckPanel({
  check,
  onAnswer,
}: {
  check: PainCheck
  onAnswer: (pain: number | null) => void
}) {
  const day = new Date(check.date + 'T12:00:00').toLocaleDateString(undefined, {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
  })
  return (
    <Panel long title="Any pain now?">
      <p>
        This is about {check.template_name} on {day}. Your plan&apos;s pain rule uses the answer for{' '}
        {check.ladder}.
      </p>
      <Scale
        label="Pain now"
        hint="0 is none, 10 is the worst."
        hideLabel
        options={PAIN}
        value={null}
        onPick={onAnswer}
      />
      <Button onClick={() => onAnswer(null)}>Skip</Button>
    </Panel>
  )
}
