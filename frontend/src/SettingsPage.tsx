import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { api } from './api/client'
import { clearToken } from './auth/token'
import { REST_CHOICES, getRestSeconds, setRestSeconds } from './lib/settings'
import type { FailedOp } from './offline/db'
import { dismissFailed, failed } from './offline/outbox'
import { syncNow, useSyncState } from './offline/sync'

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
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-6 p-5 pb-safe">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Settings</h1>
        <Link to="/" className="text-neutral-400">
          Done
        </Link>
      </header>

      <section className="flex flex-col gap-2">
        <h2 className="text-neutral-400">Rest between sets</h2>
        <div className="grid grid-cols-3 gap-2">
          {REST_CHOICES.map((seconds) => (
            <button
              key={seconds}
              type="button"
              onClick={() => {
                setRestSeconds(seconds)
                setRest(seconds)
              }}
              className={`h-12 rounded-xl ${rest === seconds ? 'bg-amber-500 text-neutral-950' : 'bg-neutral-800'}`}
            >
              {seconds % 60 === 0
                ? `${seconds / 60} min`
                : `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`}
            </button>
          ))}
        </div>
      </section>

      <section className="flex flex-col gap-2">
        <h2 className="text-neutral-400">Sync</h2>
        <p>
          {sync.waiting === 0 ? 'Everything is synced.' : `${sync.waiting} writes waiting.`}
          {!sync.online && ' Offline.'}
        </p>
        <button
          type="button"
          onClick={() => void syncNow()}
          className="h-12 rounded-xl bg-neutral-800"
        >
          Sync now
        </button>
        {broken.length > 0 && (
          <div className="flex flex-col gap-2 rounded-xl bg-red-950/40 p-3">
            <p className="text-red-300">The server refused these writes. They are kept here:</p>
            {broken.map((op) => (
              <div key={op.id} className="text-sm">
                <p className="font-mono text-xs text-neutral-400">
                  {op.method} {op.path} → {op.status}
                </p>
                <pre className="overflow-x-auto text-xs text-neutral-500">
                  {JSON.stringify(op.response)}
                </pre>
                <button
                  type="button"
                  className="text-red-300 underline"
                  onClick={() => void dismissFailed(op.id!).then(() => failed().then(setBroken))}
                >
                  Dismiss
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <button
        type="button"
        onClick={() => void signOut()}
        className="mt-auto h-12 rounded-xl text-red-400 ring-1 ring-red-900"
      >
        Sign out
      </button>
    </main>
  )
}
