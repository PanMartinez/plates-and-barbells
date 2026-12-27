import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'
import { isReadable, loadAppearance, refreshAppearance } from './appearance'
import AppearanceSettings from './AppearanceSettings'
import { APPEARANCE_KEY, DEFAULT_APPEARANCE } from './css'
import { tokens } from './tokens'

const cssVar = (name: string) => document.documentElement.style.getPropertyValue(name)
const pick = (name: string) => userEvent.click(screen.getByRole('button', { name }))

afterEach(() => {
  localStorage.clear()
  document.documentElement.removeAttribute('style')
})

describe('AppearanceSettings', () => {
  it('applies and saves a preset, and restores it later', async () => {
    render(<AppearanceSettings />)
    await pick('Cyan')
    await pick('Ice')
    expect(cssVar('--signal')).toBe('#5fd4c4')
    expect(cssVar('--fg')).toBe('#dfe9ff')
    expect(loadAppearance()).toEqual({ ...DEFAULT_APPEARANCE, signal: '#5fd4c4', fg: '#dfe9ff' })
  })

  it('turns scanlines and glow off', async () => {
    render(<AppearanceSettings />)
    await pick('Scanlines on')
    await pick('Glow on')
    expect(cssVar('--scanline')).toBe('transparent')
    expect(cssVar('--glow')).toBe('none')
    expect(loadAppearance()).toMatchObject({ scanlines: false, glow: false })
  })

  it('blocks a custom colour with too little contrast', () => {
    render(<AppearanceSettings />)
    const input = screen.getByLabelText('Custom signal')
    fireEvent.change(input, { target: { value: '#1a2a80' } })
    expect(screen.getByRole('alert')).toHaveTextContent('Too dark to read')
    expect(localStorage.getItem(APPEARANCE_KEY)).toBeNull()
    fireEvent.change(input, { target: { value: '#ff99cc' } })
    expect(screen.queryByRole('alert')).toBeNull()
    expect(cssVar('--signal')).toBe('#ff99cc')
  })

  it('resets to the default', async () => {
    render(<AppearanceSettings />)
    await pick('Orange')
    await pick('Reset to default')
    expect(cssVar('--signal')).toBe('')
    expect(loadAppearance()).toEqual(DEFAULT_APPEARANCE)
  })
})

it('ignores invalid saved values', () => {
  localStorage.setItem(
    APPEARANCE_KEY,
    JSON.stringify({ signal: 'red', fg: '#000000', glow: false }),
  )
  expect(loadAppearance()).toEqual({ ...DEFAULT_APPEARANCE, glow: false })
  localStorage.setItem(APPEARANCE_KEY, '{broken')
  expect(loadAppearance()).toEqual(DEFAULT_APPEARANCE)
})

it('replaces values saved by an older version, and keeps the choices', () => {
  const vars = { '--scanline': 'rgba(0, 0, 0, 0.22)', '--signal': '#4dff88' }
  localStorage.setItem(APPEARANCE_KEY, JSON.stringify({ signal: '#4dff88', vars }))
  refreshAppearance()
  expect(JSON.parse(localStorage.getItem(APPEARANCE_KEY)!).vars['--scanline']).toBe(
    tokens.color.scanline,
  )
  expect(loadAppearance().signal).toBe('#4dff88')
})

it('saves nothing when nothing was chosen', () => {
  refreshAppearance()
  expect(localStorage.getItem(APPEARANCE_KEY)).toBeNull()
})

it('offers only readable presets', () => {
  const all = [...Object.values(tokens.presets.signal), ...Object.values(tokens.presets.fg)]
  expect(all.every(isReadable)).toBe(true)
})
