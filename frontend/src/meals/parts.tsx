import type { ReactNode } from 'react'
import { NavLink } from 'react-router'
import { WEEKDAYS } from '../lib/weekdays'
import { BottomNav, Choice } from '../ui/kit'
import ScreenHeader from '../ui/ScreenHeader'
import type { Weekday } from './meals'

const TABS = [
  { to: '/meals', label: 'Menu' },
  { to: '/meals/shopping', label: 'Shopping' },
  { to: '/meals/plans', label: 'Plans' },
]

/** The frame of the three meals screens. */
export function MealsScreen({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
      <ScreenHeader title={title} />
      <nav aria-label="Meals" className="grid grid-cols-3 gap-2">
        {TABS.map(({ to, label }) => (
          <NavLink
            key={to}
            to={to}
            end
            className={({ isActive }) =>
              `frame flex min-h-12 items-center justify-center ${isActive ? 'bg-fg text-bg' : 'bg-bg'}`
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
    <div className="grid grid-cols-7 gap-1.5" role="group" aria-label="Day">
      {Object.entries(WEEKDAYS).map(([key, label]) => (
        <Choice
          key={key}
          compact
          selected={day === key}
          aria-label={label}
          onClick={() => onPick(key as Weekday)}
        >
          {label.slice(0, 3)}
        </Choice>
      ))}
    </div>
  )
}
