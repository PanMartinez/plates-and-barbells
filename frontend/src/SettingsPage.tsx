import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from './api/client'
import { clearToken } from './auth/token'
import { REST_CHOICES, getRestSeconds, setRestSeconds } from './lib/settings'
import type { FailedOp } from './offline/db'
import { dismissFailed, failed } from './offline/outbox'
import { syncNow, useSyncState } from './offline/sync'
import AppearanceSettings from './theme/AppearanceSettings'
import { Alert, BottomNav, Button, Choice, HeaderTag, PageTitle, SectionHeader } from './ui/kit'
import SyncBadge from './ui/SyncBadge'

export default function SettingsPage({ onSignedOut }: { onSignedOut: () => void }) {
  const navigate = useNavigate()
  const sync = useSyncState()
  const [rest, setRest] = useState(getRestSeconds)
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
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pt-5">
      <header className="flex items-center justify-between">
        <HeaderTag />
        <SyncBadge />
      </header>
      <PageTitle>Settings</PageTitle>

      <section className="flex flex-col gap-3">
        <h2>
          <SectionHeader label="Rest between sets" />
        </h2>
        <div className="grid grid-cols-3 gap-2">
          {REST_CHOICES.map((seconds) => (
            <Choice
              key={seconds}
              selected={rest === seconds}
              onClick={() => {
                setRestSeconds(seconds)
                setRest(seconds)
              }}
            >
              {seconds % 60 === 0
                ? `${seconds / 60} min`
                : `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`}
            </Choice>
          ))}
        </div>
      </section>

      <section className="flex flex-col gap-3">
        <h2>
          <SectionHeader label="Claude" />
        </h2>
        <p>Connect Claude to your log, and change what it is asked.</p>
        <Button onClick={() => navigate('/settings/claude')}>Set up Claude</Button>
      </section>

      <AppearanceSettings />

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
              <div key={op.id} className="flex flex-col gap-2 border-2 border-fg p-3">
                <p className="break-all normal-case">
                  {op.method} {op.path} &gt; {op.status}
                </p>
                <pre className="overflow-x-auto normal-case">{JSON.stringify(op.response)}</pre>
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
