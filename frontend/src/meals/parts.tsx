import type { ReactNode } from 'react'
import { NavLink } from 'react-router'
import { WEEKDAYS } from '../lib/weekdays'
import { BottomNav, Choice, HeaderTag, PageTitle } from '../ui/kit'
import SyncBadge from '../ui/SyncBadge'
import type { Weekday } from './meals'

const TABS = [
  { to: '/meals', label: 'Menu' },
  { to: '/meals/shopping', label: 'Shopping' },
  { to: '/meals/plans', label: 'Plans' },
]

/** The frame of the three meals screens. */
export function MealsScreen({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pt-5">
      <header className="flex items-center justify-between gap-3">
        <HeaderTag />
        <SyncBadge settings />
      </header>
      <PageTitle>{title}</PageTitle>
      <nav aria-label="Meals" className="grid grid-cols-3 gap-2">
        {TABS.map(({ to, label }) => (
          <NavLink
            key={to}
            to={to}
            end
            className={({ isActive }) =>
              `flex min-h-12 items-center justify-center border-2 border-fg ${isActive ? 'bg-fg text-bg' : ''}`
            }
          >
            {label}
          </NavLink>
        ))}
      </nav>
      {children}
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}

export function DayPicker({ day, onPick }: { day: Weekday; onPick: (day: Weekday) => void }) {
  return (
    <div className="grid grid-cols-7 gap-1" role="group" aria-label="Day">
      {Object.entries(WEEKDAYS).map(([key, label]) => (
        <Choice
          key={key}
          compact
          selected={day === key}
          aria-label={label}
          onClick={() => onPick(key as Weekday)}
        >
          {key}
        </Choice>
      ))}
    </div>
  )
}
