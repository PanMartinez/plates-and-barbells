import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { api } from './api/client'
import { clearToken } from './auth/token'
import type { FailedOp } from './offline/db'
import { dismissFailed, failed } from './offline/outbox'
import { syncNow, useSyncState } from './offline/sync'
import AppearanceSettings from './theme/AppearanceSettings'
import { Alert, BottomNav, Button, PageTitle, SectionHeader } from './ui/kit'

export default function SettingsPage({ onSignedOut }: { onSignedOut: () => void }) {
  const navigate = useNavigate()
  const location = useLocation()
  const sync = useSyncState()
  const [broken, setBroken] = useState<FailedOp[]>([])

  useEffect(() => {
    void failed().then(setBroken)
  }, [sync.failed])

  async function signOut() {
    if (
      sync.waiting > 0 &&
      !window.confirm(
        `${sync.waiting} writes have not synced yet. They stay on this phone and sync after you sign in again. Sign out?`,
      )
    )
      return
    await api.POST('/auth/logout').catch(() => undefined)
    clearToken()
    onSignedOut()
    navigate('/login')
  }

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
      <header className="flex items-center justify-between gap-3">
        <PageTitle>Settings</PageTitle>
        <Button fit onClick={() => (location.key === 'default' ? navigate('/') : navigate(-1))}>
          Back
        </Button>
      </header>

      <AppearanceSettings />

      <section className="flex flex-col gap-3">
        <h2>
          <SectionHeader label="Claude" />
        </h2>
        <p>Connect Claude to your log, and change what it is asked.</p>
        <Button onClick={() => navigate('/settings/claude')}>Set up Claude</Button>
      </section>

      <section className="flex flex-col gap-3">
        <h2>
          <SectionHeader label="Sync" />
        </h2>
        <p>
          {sync.waiting === 0 ? 'Everything is synced.' : `${sync.waiting} writes waiting.`}
          {!sync.online && ' Offline.'}
        </p>
        <Button onClick={() => void syncNow()}>Sync now</Button>
        {broken.length > 0 && (
          <>
            <Alert>The server refused these writes. They are kept here:</Alert>
            {broken.map((op) => (
              <div key={op.id} className="flex flex-col gap-2 frame p-3">
                <p className="break-all">
                  {op.method} {op.path} &gt; {op.status}
                </p>
                <pre className="overflow-x-auto">{JSON.stringify(op.response)}</pre>
                <Button
                  onClick={() => void dismissFailed(op.id!).then(() => failed().then(setBroken))}
                >
                  Dismiss
                </Button>
              </div>
            ))}
          </>
        )}
      </section>

      <section className="flex flex-col gap-3">
        <h2>
          <SectionHeader label="Account" />
        </h2>
        <Button onClick={() => void signOut()}>Sign out</Button>
      </section>
      <BottomNav />
    </main>
  )
}
