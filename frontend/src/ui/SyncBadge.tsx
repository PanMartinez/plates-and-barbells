import { Link } from 'react-router'
import { useSyncState } from '../offline/sync'

/**
 * Shows whether everything has reached the server, and opens Settings. With `settings` it says
 * so, when there is nothing more urgent to say.
 */
export default function SyncBadge({ settings = false }: { settings?: boolean }) {
  const { waiting, failed, online, needsLogin } = useSyncState()
  let text = settings ? 'Saved · Settings' : 'Saved'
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
    text = settings ? 'Offline · Settings' : 'Offline'
  }
  return (
    <Link
      to="/settings"
      className="flex min-h-11 min-w-11 items-center justify-end text-right"
      aria-live="polite"
    >
      <span className={tone}>{text}</span>
    </Link>
  )
}
