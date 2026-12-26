import { useState } from 'react'
import type { ReportPut } from '../api/client'
import { PrimaryButton, SectionHeader, TextArea } from '../ui/kit'
import Scale, { FIVE, PAIN } from './Scale'

const SORENESS = ['none', 'mild', 'strong'] as const
type Soreness = (typeof SORENESS)[number]

export default function ReportForm({
  muscleGroups,
  saving,
  onSave,
}: {
  /** Muscle groups of the previous session, to ask about soreness. */
  muscleGroups: string[]
  saving: boolean
  onSave: (report: ReportPut) => void
}) {
  const [pain, setPain] = useState<number | null>(null)
  const [effort, setEffort] = useState<number | null>(null)
  const [energy, setEnergy] = useState<number | null>(null)
  const [sleep, setSleep] = useState<number | null>(null)
  const [soreness, setSoreness] = useState<Record<string, Soreness>>({})
  const [note, setNote] = useState('')
  const complete = pain !== null && effort !== null && energy !== null && sleep !== null

  return (
    <section className="flex flex-col gap-4">
      <h2>
        <SectionHeader label="Report" />
      </h2>
      <Scale
        label="Shoulder or joint pain"
        hint="0 = none"
        options={PAIN}
        value={pain}
        onPick={setPain}
      />
      <Scale
        label="Overall effort"
        hint="5 = max"
        options={FIVE}
        value={effort}
        onPick={setEffort}
      />
      <Scale
        label="Energy going in"
        hint="5 = best"
        options={FIVE}
        value={energy}
        onPick={setEnergy}
      />
      <Scale label="Sleep before" hint="5 = best" options={FIVE} value={sleep} onPick={setSleep} />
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
