import { useState } from 'react'
import type { PainEntry } from '../api/client'
import { newId } from '../lib/id'
import { SelectField, TextField, Toggle } from '../ui/fields'
import { Button, ConfirmButton, PrimaryButton } from '../ui/kit'
import Scale, { PAIN } from '../workout/Scale'

export const KINDS: Record<PainEntry['kind'], string> = {
  pain: 'Pain',
  contusion: 'Contusion (bruise)',
  strain: 'Strain',
  other: 'Other',
}

/** Today where the user is, as 2027-01-04. */
export const today = () => new Date().toLocaleDateString('en-CA')

/** Adds or changes one entry. Nothing about the body part is assumed: the user writes it. */
export default function PainEditor({
  initial,
  areas,
  onSave,
  onDelete,
  onCancel,
}: {
  initial?: PainEntry
  /** Body parts used before, offered while typing. */
  areas: string[]
  onSave: (entry: PainEntry) => void
  onDelete?: () => void
  onCancel: () => void
}) {
  const [draft, setDraft] = useState({
    id: initial?.id ?? newId(),
    kind: initial?.kind ?? ('pain' as const),
    body_area: initial?.body_area ?? '',
    severity: initial?.severity ?? null,
    started_on: initial?.started_on ?? today(),
    healed_on: initial?.healed_on ?? null,
    note: initial?.note ?? '',
  })
  const update = (part: Partial<typeof draft>) => setDraft({ ...draft, ...part })
  const area = draft.body_area.trim()
  const datesFit =
    draft.started_on !== '' &&
    (draft.healed_on === null || (draft.healed_on !== '' && draft.healed_on >= draft.started_on))

  return (
    <section
      className="frame-signal flex flex-col gap-3 p-3.5"
      aria-label={initial ? 'Edit entry' : 'New entry'}
    >
      <SelectField
        label="What is it"
        value={draft.kind}
        options={Object.entries(KINDS).map(([value, label]) => ({ value, label }))}
        onChange={(kind) => update({ kind: kind as PainEntry['kind'] })}
      />
      <TextField
        label="Where"
        placeholder="Left knee"
        value={draft.body_area}
        suggestions={areas}
        onChange={(text) => update({ body_area: text.slice(0, 64) })}
      />
      <Scale
        label="How bad"
        hint="0 is none, 10 is the worst."
        options={PAIN}
        value={draft.severity}
        onPick={(severity) => update({ severity })}
      />
      <TextField
        label="Since"
        type="date"
        value={draft.started_on}
        onChange={(started_on) => update({ started_on })}
      />
      <Toggle
        value={draft.healed_on !== null}
        onChange={(healed) => update({ healed_on: healed ? today() : null })}
      >
        Healed
      </Toggle>
      {draft.healed_on !== null && (
        <TextField
          label="Healed on"
          type="date"
          value={draft.healed_on}
          onChange={(healed_on) => update({ healed_on })}
        />
      )}
      {!datesFit && <p>Give both dates, with the healed date on or after the first one.</p>}
      <TextField
        label="Note"
        multiline
        value={draft.note}
        onChange={(note) => update({ note: note.slice(0, 4000) })}
      />
      <PrimaryButton
        disabled={!area || draft.severity === null || !datesFit}
        onClick={() => {
          if (draft.severity === null) return
          onSave({
            ...draft,
            severity: draft.severity,
            body_area: area,
            note: draft.note.trim() || null,
          })
        }}
      >
        Save entry
      </PrimaryButton>
      <Button onClick={onCancel}>Cancel</Button>
      {onDelete && (
        <ConfirmButton
          question="Delete this entry? If it is over, mark it as healed to keep the record."
          confirm="Delete"
          onConfirm={onDelete}
        >
          Delete
        </ConfirmButton>
      )}
    </section>
  )
}

export const areasOf = (entries: PainEntry[]) => [...new Set(entries.map((e) => e.body_area))]
