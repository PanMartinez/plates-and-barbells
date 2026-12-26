import { useState, type ComponentProps, type ReactNode } from 'react'
import { Link, NavLink } from 'react-router'

/** Terminal building blocks. The design is described in docs/design.md. */

export function PageTitle({ children }: { children: ReactNode }) {
  return (
    <h1 className="text-title">
      {children}
      <span aria-hidden className="cursor text-signal">
        _
      </span>
    </h1>
  )
}

export function HeaderTag() {
  return <span className="bg-fg px-2 py-1 text-bg">Plates and Barbells</span>
}

export function Panel({ label, children }: { label: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2 border-2 border-fg p-3">
      <p>{label}</p>
      {children}
    </section>
  )
}

export function HeroStat({ value, unit }: { value: ReactNode; unit?: string }) {
  return (
    <p className="flex items-baseline gap-2">
      <span className="glow text-hero text-signal">{value}</span>
      {unit && <span className="text-secondary">{unit}</span>}
    </p>
  )
}

export function ProgressBar({ label, value, max }: { label: string; value: number; max: number }) {
  const percent = max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={max}
      className="border-2 border-fg p-0.5"
    >
      <div className="segments" style={{ width: `${percent}%` }} />
    </div>
  )
}

export function SectionHeader({ label, count }: { label: string; count?: ReactNode }) {
  return (
    <span className="flex w-full items-end justify-between border-b-2 border-dashed border-fg pb-1">
      <span>{label}</span>
      <span>{count}</span>
    </span>
  )
}

const MARKS = { done: '[X]', current: '[>]', pending: '[ ]' } as const

/** One list line. With onClick it becomes a button with a full-size touch target. */
export function ListRow({
  status,
  value,
  onClick,
  disabled,
  children,
}: {
  status: keyof typeof MARKS
  value?: ReactNode
  onClick?: () => void
  disabled?: boolean
  children: ReactNode
}) {
  const className = `flex w-full items-center gap-2 text-left ${status === 'current' ? 'text-signal' : ''}`
  const content = (
    <>
      <span aria-hidden className="shrink-0 whitespace-pre">
        {MARKS[status]}
      </span>
      <span className="min-w-0 flex-1 break-words">{children}</span>
      {status !== 'pending' && <span className="sr-only">{status}</span>}
      <span className="max-w-1/2 shrink-0 text-right">{value}</span>
    </>
  )
  if (!onClick) return <div className={`${className} min-h-[26px]`}>{content}</div>
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`${className} min-h-11 py-1.5 disabled:opacity-50`}
    >
      {content}
    </button>
  )
}

/**
 * A filled action button. The hazard stripe marks the screen's main action; turn it off for
 * repeated or side-by-side buttons. Brackets are hidden from screen readers.
 */
export function PrimaryButton({
  stripe = true,
  children,
  ...props
}: ComponentProps<'button'> & { stripe?: boolean }) {
  return (
    <div className="flex w-full flex-col gap-2">
      {stripe && <div aria-hidden className="hazard" />}
      <button
        type="button"
        {...props}
        className="min-h-12 w-full bg-signal text-secondary text-on-signal disabled:opacity-50"
      >
        <span aria-hidden>{'[ '}</span>
        {children}
        <span aria-hidden>{' ]'}</span>
      </button>
    </div>
  )
}

/** A primary button that opens another site or app. */
export function PrimaryLink({ children, ...props }: ComponentProps<'a'>) {
  return (
    <a
      target="_blank"
      rel="noreferrer"
      {...props}
      className="flex min-h-12 w-full items-center justify-center bg-signal px-2 text-center text-secondary text-on-signal"
    >
      <span aria-hidden className="whitespace-pre">
        {'[ '}
      </span>
      {children}
      <span aria-hidden className="whitespace-pre">
        {' ]'}
      </span>
    </a>
  )
}

/** Full width, or only as wide as its label with `fit`. */
export function Button({ fit, ...props }: ComponentProps<'button'> & { fit?: boolean }) {
  return (
    <button
      type="button"
      {...props}
      className={`min-h-12 border-2 border-fg px-3 disabled:opacity-50 ${fit ? 'shrink-0' : 'w-full'}`}
    />
  )
}

/** One option of a group, or an on/off setting. Selected is inverted. */
export function Choice({
  selected,
  compact,
  ...props
}: ComponentProps<'button'> & { selected: boolean; compact?: boolean }) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      {...props}
      className={`min-h-12 w-full border-2 border-fg ${compact ? 'px-0' : 'px-3'} ${selected ? 'bg-fg text-bg' : ''}`}
    />
  )
}

export function Input(props: ComponentProps<'input'>) {
  return (
    <input
      {...props}
      className="h-12 w-full border-2 border-fg bg-bg px-3 caret-signal placeholder:text-fg/70 placeholder:uppercase focus:border-signal"
    />
  )
}

export function TextArea(props: ComponentProps<'textarea'>) {
  return (
    <textarea
      rows={2}
      {...props}
      className="w-full border-2 border-fg bg-bg p-3 caret-signal placeholder:text-fg/70 placeholder:uppercase focus:border-signal"
    />
  )
}

export function Alert({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="bg-fg px-2 py-1 text-bg">
      <span aria-hidden>[!] </span>
      {children}
    </p>
  )
}

const DESTINATIONS = [
  { to: '/', label: 'Today' },
  { to: '/history', label: 'History' },
  { to: '/plans', label: 'Plans' },
  { to: '/meals', label: 'Meals' },
] as const

export function BackLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link to={to} className="flex min-h-11 items-center self-start">
      <span aria-hidden className="whitespace-pre">
        {'< '}
      </span>
      {children}
    </Link>
  )
}

/** For anything that cannot be undone: the first tap only asks. */
export function ConfirmButton({
  children,
  question,
  confirm,
  disabled,
  onConfirm,
}: {
  children: ReactNode
  question: string
  confirm: string
  disabled?: boolean
  onConfirm: () => void
}) {
  const [asking, setAsking] = useState(false)
  if (!asking) {
    return (
      <Button disabled={disabled} onClick={() => setAsking(true)}>
        {children}
      </Button>
    )
  }
  return (
    <div className="flex flex-col gap-2 border-2 border-signal p-3">
      <p>{question}</p>
      <div className="flex gap-2">
        <Button onClick={() => setAsking(false)}>Cancel</Button>
        <Button
          onClick={() => {
            setAsking(false)
            onConfirm()
          }}
        >
          {confirm}
        </Button>
      </div>
    </div>
  )
}

/** Four at most, so Settings is opened from the sync badge in the corner. */
export function BottomNav() {
  return (
    <nav className="sticky bottom-0 flex gap-2 bg-bg pt-3 pb-safe">
      {DESTINATIONS.map(({ to, label }) => (
        <NavLink
          key={to}
          to={to}
          end={to === '/'}
          className={({ isActive }) =>
            `flex h-12 flex-1 items-center max-[360px]:flex-auto justify-center border-2 border-fg ${isActive ? 'bg-fg text-bg' : ''}`
          }
        >
          {label}
        </NavLink>
      ))}
    </nav>
  )
}
