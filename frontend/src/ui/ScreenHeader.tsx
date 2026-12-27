import { Link } from 'react-router'
import { PageTitle } from './kit'
import SyncStatus from './SyncStatus'

/** The top of every main screen: its title, the way to Settings, and any sync trouble. */
export default function ScreenHeader({ title }: { title: string }) {
  return (
    <header className="flex flex-col gap-1">
      <div className="flex items-center justify-between gap-3">
        <PageTitle>{title}</PageTitle>
        <Link to="/settings" className="frame flex min-h-12 shrink-0 items-center bg-bg px-3">
          Settings
        </Link>
      </div>
      <SyncStatus />
    </header>
  )
}
