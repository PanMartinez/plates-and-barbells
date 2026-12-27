import {
  APPEARANCE_KEY,
  DEFAULT_APPEARANCE,
  appearanceVars,
  contrast,
  type Appearance,
} from './css'
import { tokens } from './tokens'

export const MIN_CONTRAST = 4.5

export const isReadable = (color: string) => contrast(color, tokens.color.bg) >= MIN_CONTRAST

const usable = (color: unknown): color is string =>
  typeof color === 'string' && /^#[0-9a-f]{6}$/i.test(color) && isReadable(color)

/** The saved choice. Anything missing or invalid falls back to its default. */
export function loadAppearance(): Appearance {
  let saved: Partial<Appearance> | null = null
  try {
    saved = JSON.parse(localStorage.getItem(APPEARANCE_KEY) ?? 'null')
  } catch {
    // unreadable: use the defaults
  }
  return {
    signal: usable(saved?.signal) ? saved.signal : DEFAULT_APPEARANCE.signal,
    fg: usable(saved?.fg) ? saved.fg : DEFAULT_APPEARANCE.fg,
    scanlines: saved?.scanlines !== false,
    glow: saved?.glow !== false,
  }
}

/** Applies the choice at once and saves it, with the variables the boot script needs. */
export function saveAppearance(appearance: Appearance): void {
  const vars = appearanceVars(appearance)
  for (const [name, value] of Object.entries(vars)) {
    document.documentElement.style.setProperty(name, value)
  }
  localStorage.setItem(APPEARANCE_KEY, JSON.stringify({ ...appearance, vars }))
}

/** Rewrites variables saved by an older version of the app, whose values may have changed since. */
export function refreshAppearance(): void {
  if (localStorage.getItem(APPEARANCE_KEY) !== null) saveAppearance(loadAppearance())
}

export function resetAppearance(): void {
  for (const name of Object.keys(appearanceVars(DEFAULT_APPEARANCE))) {
    document.documentElement.style.removeProperty(name)
  }
  localStorage.removeItem(APPEARANCE_KEY)
}
