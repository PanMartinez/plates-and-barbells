import { afterEach, describe, expect, it } from 'vitest'
import {
  APPEARANCE_KEY,
  DEFAULT_APPEARANCE,
  appearanceVars,
  bootScript,
  contrast,
  onSignal,
  rootCss,
} from './css'

const root = document.documentElement
const boot = () => new Function(bootScript)()

afterEach(() => {
  localStorage.clear()
  root.removeAttribute('style')
})

describe('contrast', () => {
  it('matches the WCAG extremes', () => {
    expect(contrast('#000000', '#ffffff')).toBeCloseTo(21)
    expect(contrast('#4dff88', '#4dff88')).toBe(1)
  })

  it('picks dark text on bright signals and light text on dark ones', () => {
    expect(onSignal('#ffb000')).toBe('#0d1013')
    expect(onSignal('#1a2a80')).toBe('#e9e4d6')
  })
})

describe('boot script', () => {
  it('applies the saved colours', () => {
    const vars = appearanceVars({ ...DEFAULT_APPEARANCE, signal: '#4dff88', glow: false })
    localStorage.setItem(APPEARANCE_KEY, JSON.stringify({ vars }))
    boot()
    expect(root.style.getPropertyValue('--signal')).toBe('#4dff88')
    expect(root.style.getPropertyValue('--glow')).toBe('none')
  })

  it.each([null, 'not json', '{}', 'null'])('keeps the defaults when saved data is %s', (saved) => {
    if (saved !== null) localStorage.setItem(APPEARANCE_KEY, saved)
    expect(boot).not.toThrow()
    expect(root.style.length).toBe(0)
  })
})

it('defines the default tokens', () => {
  expect(rootCss()).toContain('--signal:#ffb000;--on-signal:#0d1013')
})
