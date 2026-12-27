import { useState, type ComponentProps, type ReactNode } from 'react'
import { Link, NavLink } from 'react-router'

/** Terminal building blocks. The design is described in docs/design.md. */

export function PageTitle({ children }: { children: ReactNode }) {
  return <h1 className="font-display text-title">{children}</h1>
}

/**
 * A box with either a small label or a heading. `long` is for sentences: larger type, looser lines
 * and more room. `strong` marks the one box that matters now.
 */
export function Panel({
  label,
  title,
  action,
  long,
  strong,
  children,
}: {
  label?: string
  title?: string
  action?: ReactNode
  long?: boolean
  strong?: boolean
  children: ReactNode
}) {
  return (
    <section
      className={`flex flex-col ${strong ? 'frame-strong' : 'frame'} ${long ? 'gap-3 px-4 pt-4 pb-5 text-long' : 'gap-2.5 p-3.5'}`}
    >
      {label && <p className="text-label text-soft">{label}</p>}
      {(title || action) && (
        <div className="flex items-center justify-between gap-3">
          <h2 className="min-w-0 text-heading font-semibold break-words">{title}</h2>
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

export function HeroStat({ value, unit }: { value: ReactNode; unit?: string }) {
  return (
    <p className="flex items-baseline gap-2">
      <span className="glow font-display text-hero text-signal">{value}</span>
      {unit && <span>{unit}</span>}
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
      className="h-2.5 w-full bg-raised"
    >
      <div className="h-full bg-signal" style={{ width: `${percent}%` }} />
    </div>
  )
}

export function SectionHeader({ label, count }: { label: string; count?: ReactNode }) {
  return (
    <span className="flex w-full items-baseline justify-between gap-3">
      <span className="text-heading font-semibold">{label}</span>
      <span className="shrink-0 text-label text-soft">{count}</span>
    </span>
  )
}

const MARKS = { done: '[X]', current: '[>]', pending: '[ ]' } as const

/**
 * One list line. With onClick it becomes a button with a full-size touch target. Leave `status` out
 * for lines that only open something. `bright` keeps finished lines as clear as the rest: for
 * records, where done does not mean out of the way.
 */
export function ListRow({
  status,
  bright,
  value,
  onClick,
  disabled,
  children,
}: {
  status?: keyof typeof MARKS
  bright?: boolean
  value?: ReactNode
  onClick?: () => void
  disabled?: boolean
  children: ReactNode
}) {
  const tone =
    status === 'current' ? 'text-signal' : status === 'done' && !bright ? 'text-soft' : ''
  const className = `flex w-full items-center gap-3 border-b border-raised text-left ${tone}`
  const content = (
    <>
      {status && (
        <span aria-hidden className="shrink-0 whitespace-pre">
          {MARKS[status]}
        </span>
      )}
      <span className="min-w-0 flex-1 break-words">{children}</span>
      {status && status !== 'pending' && <span className="sr-only">{status}</span>}
      <span className="max-w-1/2 shrink-0 text-right text-label text-soft">{value}</span>
    </>
  )
  if (!onClick) return <div className={`${className} min-h-9 py-1`}>{content}</div>
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`${className} min-h-12 py-2 disabled:opacity-50`}
    >
      {content}
    </button>
  )
}

const primary =
  'flex min-h-14 w-full items-center justify-center bg-signal px-3 py-2 text-center text-heading font-semibold text-on-signal disabled:opacity-50'

/** The screen's main action. One is in view at a time, apart from an open editor's own. */
export function PrimaryButton(props: ComponentProps<'button'>) {
  return <button type="button" {...props} className={primary} />
}

/** A primary button that opens another site or app. */
export function PrimaryLink(props: ComponentProps<'a'>) {
  return <a target="_blank" rel="noreferrer" {...props} className={primary} />
}

/** Full width, or only as wide as its label with `fit`. */
export function Button({ fit, ...props }: ComponentProps<'button'> & { fit?: boolean }) {
  return (
    <button
      type="button"
      {...props}
      className={`frame min-h-12 bg-bg px-3 py-1.5 disabled:opacity-50 ${fit ? 'shrink-0' : 'w-full'}`}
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
      className={`frame min-h-12 w-full ${compact ? 'px-0' : 'px-3'} py-1.5 ${selected ? 'bg-fg text-bg' : 'bg-bg'}`}
    />
  )
}

export function Input(props: ComponentProps<'input'>) {
  return (
    <input
      {...props}
      className="frame h-12 w-full bg-bg px-3 caret-signal placeholder:text-soft focus:border-signal"
    />
  )
}

/** Grows with its text, from `rows` lines up to most of the screen. */
export function TextArea({ rows = 2, ...props }: ComponentProps<'textarea'>) {
  return (
    <textarea
      rows={rows}
      {...props}
      style={{ minHeight: `calc(${rows}lh + 1.75rem)` }}
      className="frame field-sizing-content max-h-[70dvh] w-full bg-bg p-3 text-long caret-signal placeholder:text-soft focus:border-signal"
    />
  )
}

export function Alert({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="bg-fg px-3 py-2.5 text-bg">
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
    <div className="frame-signal flex flex-col gap-3 p-3.5">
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

/** Four at most, so Settings opens from the top of each screen. */
export function BottomNav() {
  return (
    <nav className="sticky bottom-0 z-10 -mx-4 grid grid-cols-4 border-t border-line bg-bg pb-nav">
      {DESTINATIONS.map(({ to, label }) => (
        <NavLink
          key={to}
          to={to}
          end={to === '/'}
          className={({ isActive }) =>
            `flex h-15 items-center justify-center ${isActive ? 'bg-fg text-bg' : ''}`
          }
        >
          {label}
        </NavLink>
      ))}
    </nav>
  )
}
