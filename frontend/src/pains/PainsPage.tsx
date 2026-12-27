import { useState } from 'react'
import type { PainEntry } from '../api/client'
import { Alert, BackLink, BottomNav, Button, ListRow, PageTitle, SectionHeader } from '../ui/kit'
import PainEditor, { KINDS, areasOf } from './PainEditor'
import { usePains } from './store'

const day = (date: string) =>
  new Date(date + 'T12:00:00').toLocaleDateString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })

/** The log of pains and injuries. It is a record: targets do not depend on it. */
export default function PainsPage() {
  const { query, entries, open, put, remove } = usePains()
  /** An entry's id, or "new". */
  const [editing, setEditing] = useState<string | null>(null)
  const healed = entries.filter((e) => e.healed_on !== null)

  const editor = (initial?: PainEntry) => (
    <PainEditor
      key={initial?.id ?? 'new'}
      initial={initial}
      areas={areasOf(entries)}
      onCancel={() => setEditing(null)}
      onSave={(entry) => {
        void put(entry)
        setEditing(null)
      }}
      onDelete={
        initial &&
        (() => {
          void remove(initial.id)
          setEditing(null)
        })
      }
    />
  )
  const row = (entry: PainEntry) =>
    editing === entry.id ? (
      editor(entry)
    ) : (
      <ListRow
        key={entry.id}
        value={`${entry.severity} of 10`}
        onClick={() => setEditing(entry.id)}
      >
        {entry.body_area}
        <span className="block text-label text-soft">
          {KINDS[entry.kind]},{' '}
          {entry.healed_on
            ? `${day(entry.started_on)} to ${day(entry.healed_on)}`
            : `since ${day(entry.started_on)}`}
        </span>
        {entry.note && <span className="block text-label">{entry.note}</span>}
      </ListRow>
    )

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
      <BackLink to="/">Today</BackLink>
      <PageTitle>Pains and injuries</PageTitle>
      <p className="text-long">
        A record for you, and for Claude when you ask it about a workout. It never changes a target
        by itself.
      </p>
      {query.isPending && <p>Loading…</p>}
      {query.isError && <Alert>Could not load your entries. Check the connection.</Alert>}

      {editing === 'new' ? (
        editor()
      ) : (
        <Button onClick={() => setEditing('new')}>Log a pain or injury</Button>
      )}
      <section>
        <SectionHeader label="Now" count={open.length} />
        {query.data && open.length === 0 && <p>Nothing open.</p>}
        {open.map(row)}
      </section>
      {healed.length > 0 && (
        <section>
          <SectionHeader label="Healed" count={healed.length} />
          {healed.map(row)}
        </section>
      )}
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}
