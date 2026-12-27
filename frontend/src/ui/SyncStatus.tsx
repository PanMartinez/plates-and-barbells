import { useSyncState } from '../offline/sync'

/** Says something only when a write has not reached the server or there is no connection. */
export default function SyncStatus() {
  const { waiting, failed, online, needsLogin } = useSyncState()
  let text = ''
  if (failed > 0) text = `${failed} not saved. See Settings.`
  else if (needsLogin && waiting > 0) text = 'Sign in to sync'
  else if (waiting > 0) text = online ? `Syncing ${waiting}` : `Offline, ${waiting} waiting`
  else if (!online) text = 'Offline'
  return (
    <p aria-live="polite" className="text-label empty:hidden">
      {text && (
        <span className={failed > 0 ? 'bg-fg px-2 py-1 text-bg' : 'text-signal'}>
          {failed > 0 && <span aria-hidden>[!] </span>}
          {text}
        </span>
      )}
    </p>
  )
}
