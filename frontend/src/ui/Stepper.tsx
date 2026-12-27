import { useState } from 'react'
import { sentence } from '../lib/text'
import { formatNumber } from '../workout/state'

const stepButton =
  'h-14 w-11 shrink-0 bg-raised text-number leading-none active:bg-fg active:text-bg'

/** A number with minus and plus buttons that can also be typed. */
export default function Stepper(props: {
  label: string
  /** Shown above the number: true for the label itself, or other text such as "Weight, kg". */
  caption?: boolean | string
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
    <div className="flex w-full min-w-0 flex-col gap-1.5">
      {props.caption && (
        <span className="text-label text-soft">
          {props.caption === true ? sentence(props.label) : props.caption}
        </span>
      )}
      <div className="flex items-center bg-bg">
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
          className="h-14 w-0 min-w-0 flex-1 bg-bg text-center font-display text-hero text-signal caret-signal placeholder:text-soft"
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
    </div>
  )
}
