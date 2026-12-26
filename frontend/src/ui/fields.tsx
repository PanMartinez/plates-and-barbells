import { useId, type ReactNode } from 'react'
import { Choice, Input, TextArea } from './kit'
import Stepper from './Stepper'

/** Labelled form fields for the editors. */

export function TextField(props: {
  label: string
  value: string | null | undefined
  onChange: (value: string) => void
  type?: 'text' | 'date'
  multiline?: boolean
  rows?: number
  /** Earlier values to pick from while typing. */
  suggestions?: string[]
  placeholder?: string
}) {
  const listId = useId()
  const shared = { value: props.value ?? '', placeholder: props.placeholder }
  return (
    <label className="flex flex-col gap-1">
      {props.label}
      {props.multiline ? (
        <TextArea
          {...shared}
          rows={props.rows ?? 2}
          onChange={(e) => props.onChange(e.target.value)}
        />
      ) : (
        <Input
          {...shared}
          type={props.type ?? 'text'}
          list={props.suggestions && listId}
          onChange={(e) => props.onChange(e.target.value)}
        />
      )}
      {props.suggestions && (
        <datalist id={listId}>
          {props.suggestions.map((s) => (
            <option key={s} value={s} />
          ))}
        </datalist>
      )}
    </label>
  )
}

export type Option = { value: string; label: string; group?: string }

export function SelectField(props: {
  label: string
  value: string
  options: Option[]
  onChange: (value: string) => void
}) {
  const groups = [...new Set(props.options.map((o) => o.group))]
  const render = (options: Option[]) =>
    options.map((o) => (
      <option key={o.value} value={o.value} className="bg-bg text-fg">
        {o.label}
      </option>
    ))
  return (
    <label className="flex flex-col gap-1">
      {props.label}
      <select
        value={props.value}
        onChange={(e) => props.onChange(e.target.value)}
        className="h-12 w-full border-2 border-fg bg-bg px-2 uppercase focus:border-signal"
      >
        {groups.map((group) => {
          const options = props.options.filter((o) => o.group === group)
          return group ? (
            <optgroup key={group} label={group} className="bg-bg text-fg">
              {render(options)}
            </optgroup>
          ) : (
            render(options)
          )
        })}
      </select>
    </label>
  )
}

/** A number that always has a value: clearing it changes nothing until a new one is typed. */
export function NumberField(props: {
  label: string
  value: number
  onChange: (value: number) => void
  min?: number
  max?: number
  step?: number
  decimal?: boolean
}) {
  const { min = 0, max = Infinity, step = 1 } = props
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="min-w-0 flex-1">{props.label}</span>
      <div className="flex w-44 shrink-0">
        <Stepper
          label={props.label}
          decimal={props.decimal}
          value={props.value}
          onChange={(value) => value !== null && props.onChange(Math.min(max, value))}
          onStep={(d) =>
            props.onChange(
              Math.min(max, Math.max(min, Math.round((props.value + d * step) * 1000) / 1000)),
            )
          }
        />
      </div>
    </div>
  )
}

export function Toggle(props: {
  value: boolean
  onChange: (value: boolean) => void
  children: ReactNode
}) {
  return (
    <Choice selected={props.value} onClick={() => props.onChange(!props.value)}>
      {props.children}
    </Choice>
  )
}
