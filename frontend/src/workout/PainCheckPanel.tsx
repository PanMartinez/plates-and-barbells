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
    month: 'short',
  })
  return (
    <Panel label={`After ${check.template_name}, ${day}`}>
      <Scale
        label="Shoulder or joint pain now"
        hint="0 = none"
        options={PAIN}
        value={null}
        onPick={onAnswer}
      />
      <Button onClick={() => onAnswer(null)}>Skip</Button>
    </Panel>
  )
}
