import { Link } from 'react-router'
import { useSyncState } from '../offline/sync'

/** Shows whether every set has reached the server. */
export default function SyncBadge() {
  const { waiting, failed, online, needsLogin } = useSyncState()
  let text = 'Saved'
  let tone = ''
  if (failed > 0) {
    text = `[!] ${failed} not saved`
    tone = 'bg-fg px-2 text-bg'
  } else if (needsLogin && waiting > 0) {
    text = 'Sign in to sync'
    tone = 'text-signal'
  } else if (waiting > 0) {
    text = online ? `Syncing ${waiting}` : `${waiting} waiting · offline`
    tone = 'text-signal'
  } else if (!online) {
    text = 'Offline'
  }
  return (
    <Link
      to="/settings"
      className="flex min-h-11 min-w-11 items-center justify-end"
      aria-live="polite"
    >
      <span className={tone}>{text}</span>
    </Link>
  )
}
