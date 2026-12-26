import { useState } from 'react'
import { formatNumber } from '../workout/state'

const stepButton =
  'h-12 w-11 shrink-0 border-2 border-fg text-secondary active:bg-fg active:text-bg'

/** A number with minus and plus buttons that can also be typed. */
export default function Stepper(props: {
  label: string
  value: number | null
  onChange: (value: number | null) => void
  onStep: (direction: 1 | -1) => void
  decimal?: boolean
  placeholder?: string
}) {
  // What is being typed, kept as text: "27." is on its way to 27.5.
  const [text, setText] = useState<string | null>(null)
  const step = (direction: 1 | -1) => {
    setText(null)
    props.onStep(direction)
  }
  return (
    <div className="flex flex-1 basis-36 items-center gap-1">
      <button
        type="button"
        aria-label={`Less ${props.label}`}
        className={stepButton}
        onClick={() => step(-1)}
      >
        −
      </button>
      <input
        aria-label={props.label}
        className="h-12 w-0 min-w-0 flex-1 border-2 border-transparent text-center text-secondary text-signal caret-signal placeholder:text-fg/70 placeholder:uppercase focus:border-signal"
        inputMode={props.decimal ? 'decimal' : 'numeric'}
        value={text ?? (props.value == null ? '' : formatNumber(props.value))}
        placeholder={props.placeholder ?? '–'}
        onFocus={(e) => e.target.select()}
        onBlur={() => setText(null)}
        onChange={(e) => {
          const typed = e.target.value.replace(',', '.')
          if (!(props.decimal ? /^\d*\.?\d*$/ : /^\d*$/).test(typed)) return
          setText(typed)
          props.onChange(/\d/.test(typed) ? Number(typed) : null)
        }}
      />
      <button
        type="button"
        aria-label={`More ${props.label}`}
        className={stepButton}
        onClick={() => step(1)}
      >
        +
      </button>
    </div>
  )
}
