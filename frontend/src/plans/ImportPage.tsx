import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { TextField } from '../ui/fields'
import { Alert, BackLink, BottomNav, Button, PageTitle, PrimaryButton } from '../ui/kit'
import PackageReview from './PackageReview'

export default function ImportPage() {
  const navigate = useNavigate()
  const fromMeals = useSearchParams()[0].has('meals')
  const [text, setText] = useState('')
  const [pkg, setPkg] = useState<Record<string, unknown> | null>(null)
  const [error, setError] = useState<string | null>(null)

  function read(json: string) {
    try {
      const parsed: unknown = JSON.parse(json)
      if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) throw new Error()
      setPkg(parsed as Record<string, unknown>)
      setError(null)
    } catch {
      setError('This is not a valid JSON plan file.')
    }
  }

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pt-5">
      <BackLink to={fromMeals ? '/meals/plans' : '/plans'}>Plans</BackLink>
      <PageTitle>Import</PageTitle>
      {pkg ? (
        <>
          <PackageReview
            pkg={pkg}
            chooseMode
            onApplied={(format) => navigate(format === 'meal-plan' ? '/meals/plans' : '/plans')}
          />
          <Button onClick={() => setPkg(null)}>Choose another file</Button>
        </>
      ) : (
        <>
          <p>You see what would change before anything is saved.</p>
          <label className="flex min-h-12 items-center justify-center border-2 border-fg px-3 focus-within:border-signal">
            Choose a file
            <input
              type="file"
              accept=".json,application/json"
              className="sr-only"
              onChange={(e) => {
                const file = e.target.files?.[0]
                if (file) void file.text().then(read)
              }}
            />
          </label>
          <TextField label="Or paste the JSON" multiline value={text} onChange={setText} />
          {error && <Alert>{error}</Alert>}
          <PrimaryButton disabled={!text.trim()} onClick={() => read(text)}>
            Check
          </PrimaryButton>
        </>
      )}
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}
