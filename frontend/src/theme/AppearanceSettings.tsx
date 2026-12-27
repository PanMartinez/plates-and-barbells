import { useState } from 'react'
import { Alert, Button, Choice, HeroStat, Panel, ProgressBar, SectionHeader } from '../ui/kit'
import {
  MIN_CONTRAST,
  isReadable,
  loadAppearance,
  resetAppearance,
  saveAppearance,
} from './appearance'
import { DEFAULT_APPEARANCE, contrast, type Appearance } from './css'
import { tokens } from './tokens'

function Presets(props: {
  label: string
  colors: Record<string, string>
  value: string
  onPick: (color: string) => void
}) {
  return (
    <div className="flex flex-col gap-2" role="group" aria-label={props.label}>
      <p>{props.label}</p>
      <div className="grid grid-cols-2 gap-2">
        {Object.entries(props.colors).map(([name, color]) => (
          <Choice key={name} selected={props.value === color} onClick={() => props.onPick(color)}>
            <span className="flex items-center justify-between">
              {name}
              <span
                aria-hidden
                className="size-5 border-2 border-bg"
                style={{ backgroundColor: color }}
              />
            </span>
          </Choice>
        ))}
      </div>
    </div>
  )
}

export default function AppearanceSettings() {
  const [appearance, setAppearance] = useState(loadAppearance)
  /** A custom colour that is too dark to use. It is shown here but never applied. */
  const [rejected, setRejected] = useState<string | null>(null)

  function change(part: Partial<Appearance>) {
    const next = { ...appearance, ...part }
    setRejected(null)
    setAppearance(next)
    saveAppearance(next)
  }

  function reset() {
    setRejected(null)
    setAppearance(DEFAULT_APPEARANCE)
    resetAppearance()
  }

  return (
    <section className="flex flex-col gap-3">
      <h2>
        <SectionHeader label="Appearance" />
      </h2>
      <Panel label="Preview">
        <HeroStat value="42.5" unit="kg" />
        <ProgressBar label="Preview" value={3} max={5} />
        <p className="text-long">Same weight, one more rep in every set.</p>
        <p className="flex min-h-11 items-center justify-between bg-signal px-3 font-semibold text-on-signal">
          <span>Set 2</span>
          <span>Now</span>
        </p>
      </Panel>
      <Presets
        label="Signal colour"
        colors={tokens.presets.signal}
        value={appearance.signal}
        onPick={(signal) => change({ signal })}
      />
      <label className="frame flex min-h-12 items-center justify-between bg-bg px-3">
        Custom signal
        <input
          type="color"
          className="h-11 w-16 bg-bg"
          value={rejected ?? appearance.signal}
          onChange={(e) => {
            const signal = e.target.value
            if (isReadable(signal)) change({ signal })
            else setRejected(signal)
          }}
        />
      </label>
      {rejected && (
        <Alert>
          Too dark to read: contrast{' '}
          {(Math.floor(contrast(rejected, tokens.color.bg) * 10) / 10).toFixed(1)}:1, needs{' '}
          {MIN_CONTRAST}:1. Not applied.
        </Alert>
      )}
      <Presets
        label="Text colour"
        colors={tokens.presets.fg}
        value={appearance.fg}
        onPick={(fg) => change({ fg })}
      />
      <div className="grid grid-cols-2 gap-2">
        <Choice
          selected={appearance.scanlines}
          onClick={() => change({ scanlines: !appearance.scanlines })}
        >
          Scanlines {appearance.scanlines ? 'on' : 'off'}
        </Choice>
        <Choice selected={appearance.glow} onClick={() => change({ glow: !appearance.glow })}>
          Glow {appearance.glow ? 'on' : 'off'}
        </Choice>
      </div>
      <Button onClick={reset}>Reset to default</Button>
    </section>
  )
}
