import { useState } from 'react'
import type { ReportPut, Schemas } from '../api/client'
import { PrimaryButton, SectionHeader, TextArea } from '../ui/kit'
import Scale, { FIVE, PAIN } from './Scale'

const SORENESS = ['none', 'mild', 'strong'] as const
type Soreness = (typeof SORENESS)[number]

export default function ReportForm({
  initial,
  muscleGroups,
  saving,
  onSave,
}: {
  /** Earlier answers, when correcting a report. */
  initial?: Schemas['ReportOut']
  /** Muscle groups of the previous session, to ask about soreness. */
  muscleGroups: string[]
  saving: boolean
  onSave: (report: ReportPut) => void
}) {
  const [pain, setPain] = useState<number | null>(initial?.pain ?? null)
  const [effort, setEffort] = useState<number | null>(initial?.effort ?? null)
  const [energy, setEnergy] = useState<number | null>(initial?.energy ?? null)
  const [sleep, setSleep] = useState<number | null>(initial?.sleep ?? null)
  const [soreness, setSoreness] = useState<Record<string, Soreness>>(initial?.soreness ?? {})
  const [note, setNote] = useState(initial?.note ?? '')
  const complete = effort !== null && energy !== null && sleep !== null

  return (
    <section className="flex flex-col gap-5">
      <h2>
        <SectionHeader label="Report" />
      </h2>
      <Scale
        label="Pain during the workout"
        hint="Optional. 0 is none, 10 is the worst."
        options={PAIN}
        value={pain}
        onPick={(value) => setPain(value === pain ? null : value)}
      />
      <Scale
        label="Overall effort"
        hint="5 is the hardest."
        options={FIVE}
        value={effort}
        onPick={setEffort}
      />
      <Scale
        label="Energy going in"
        hint="5 is the best."
        options={FIVE}
        value={energy}
        onPick={setEnergy}
      />
      <Scale
        label="Sleep before"
        hint="5 is the best."
        options={FIVE}
        value={sleep}
        onPick={setSleep}
      />
      {muscleGroups.map((group) => (
        <Scale
          key={group}
          label={`Still sore from last time: ${group.replaceAll('_', ' ')}`}
          options={SORENESS}
          value={soreness[group] ?? 'none'}
          onPick={(level) => setSoreness({ ...soreness, [group]: level })}
        />
      ))}
      <TextArea
        aria-label="Note"
        placeholder="Note (optional)"
        maxLength={4000}
        value={note}
        onChange={(e) => setNote(e.target.value)}
      />
      <PrimaryButton
        disabled={!complete || saving}
        onClick={() => {
          if (!complete) return
          onSave({
            pain,
            effort,
            energy,
            sleep,
            soreness: Object.fromEntries(muscleGroups.map((g) => [g, soreness[g] ?? 'none'])),
            note: note.trim() || null,
          })
        }}
      >
        Save report
      </PrimaryButton>
    </section>
  )
}
