import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api/client'
import { setToken } from './token'

export default function LoginPage({ onSignedIn }: { onSignedIn: () => void }) {
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const { data, response } = await api.POST('/auth/login', { body: { username, password } })
      if (data) {
        setToken(data.token)
        onSignedIn()
        navigate('/')
      } else if (response.status === 429) {
        const wait = Math.ceil(Number(response.headers.get('Retry-After') ?? 60) / 60)
        setError(`Too many attempts. Try again in ${wait} min.`)
      } else {
        setError('Wrong username or password.')
      }
    } catch {
      setError('No connection to the server.')
    } finally {
      setBusy(false)
    }
  }

  const field =
    'h-14 w-full rounded-xl bg-neutral-900 px-4 text-lg outline-none ring-1 ring-neutral-800 focus:ring-amber-500'
  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-end gap-4 p-6 pb-safe">
      <h1 className="mb-6 text-3xl font-semibold">Plates and Barbells</h1>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <input
          className={field}
          autoComplete="username"
          autoCapitalize="none"
          placeholder="Username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
        />
        <input
          className={field}
          type="password"
          autoComplete="current-password"
          placeholder="Password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        {error && <p className="text-red-400">{error}</p>}
        <button
          disabled={busy || !username || !password}
          className="h-14 rounded-xl bg-amber-500 text-lg font-semibold text-neutral-950 disabled:opacity-40"
        >
          {busy ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
    </main>
  )
}
