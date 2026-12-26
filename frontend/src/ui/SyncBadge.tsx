import { Link } from 'react-router'
import { useSyncState } from '../offline/sync'

/** Shows whether every set has reached the server. */
export default function SyncBadge() {
  const { waiting, failed, online, needsLogin } = useSyncState()
  let text = 'Saved'
  let tone = 'text-neutral-500'
  if (failed > 0) {
    text = `${failed} not saved`
    tone = 'text-red-400'
  } else if (needsLogin && waiting > 0) {
    text = 'Sign in to sync'
    tone = 'text-amber-400'
  } else if (waiting > 0) {
    text = online ? `Syncing ${waiting}` : `${waiting} waiting · offline`
    tone = 'text-amber-400'
  } else if (!online) {
    text = 'Offline'
  }
  return (
    <Link to="/settings" className={`text-sm ${tone}`} aria-live="polite">
      {text}
    </Link>
  )
}
