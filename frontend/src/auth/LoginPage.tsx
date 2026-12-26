import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api/client'
import { Alert, Input, PageTitle, PrimaryButton } from '../ui/kit'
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

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-end gap-3 p-5 pb-safe">
      <PageTitle>Plates and Barbells</PageTitle>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <Input
          autoComplete="username"
          autoCapitalize="none"
          placeholder="Username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
        />
        <Input
          type="password"
          autoComplete="current-password"
          placeholder="Password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        {error && <Alert>{error}</Alert>}
        <PrimaryButton type="submit" disabled={busy || !username || !password}>
          {busy ? 'Signing in…' : 'Sign in'}
        </PrimaryButton>
      </form>
    </main>
  )
}
