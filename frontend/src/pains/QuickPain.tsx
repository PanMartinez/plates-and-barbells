import { useState } from 'react'
import { Button } from '../ui/kit'
import PainEditor, { areasOf } from './PainEditor'
import { usePains } from './store'

/** Logs a pain or injury without leaving the screen it is on. */
export default function QuickPain() {
  const { entries, put } = usePains()
  const [editing, setEditing] = useState(false)
  const [saved, setSaved] = useState(false)
  if (editing)
    return (
      <PainEditor
        areas={areasOf(entries)}
        onCancel={() => setEditing(false)}
        onSave={(entry) => {
          void put(entry)
          setEditing(false)
          setSaved(true)
        }}
      />
    )
  return (
    <>
      <Button onClick={() => setEditing(true)}>Log a pain or injury</Button>
      {saved && <p role="status">Added to Pains and injuries.</p>}
    </>
  )
}
