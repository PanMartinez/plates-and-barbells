import { tokens } from './tokens.ts'

export type Appearance = { signal: string; fg: string; scanlines: boolean; glow: boolean }

export const DEFAULT_APPEARANCE: Appearance = {
  signal: tokens.color.signal,
  fg: tokens.color.fg,
  scanlines: true,
  glow: true,
}

/** Device setting: the chosen appearance, plus the `vars` the boot script applies. */
export const APPEARANCE_KEY = 'plates.appearance'

function luminance(hex: string): number {
  const channel = (start: number) => {
    const c = parseInt(hex.slice(start, start + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  }
  return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5)
}

/** WCAG contrast ratio of two #rrggbb colours. */
export function contrast(a: string, b: string): number {
  const [x, y] = [luminance(a), luminance(b)]
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
}

/** Dark or light text, whichever reads better on the signal colour. */
export function onSignal(signal: string): string {
  const { bg, fg } = tokens.color
  return contrast(signal, bg) >= contrast(signal, fg) ? bg : fg
}

/** The CSS variables that depend on the user's choice. */
export function appearanceVars(a: Appearance): Record<string, string> {
  return {
    '--fg': a.fg,
    '--signal': a.signal,
    '--on-signal': onSignal(a.signal),
    '--scanline': a.scanlines ? tokens.color.scanline : 'transparent',
    '--glow': a.glow
      ? `0 0 ${tokens.glow}px color-mix(in srgb, var(--signal) 55%, transparent)`
      : 'none',
  }
}

/** The :root rule with every token at its default. Injected into index.html by Vite. */
export function rootCss(): string {
  const vars = {
    '--bg': tokens.color.bg,
    ...appearanceVars(DEFAULT_APPEARANCE),
    ...Object.fromEntries(
      Object.entries(tokens.shade).map(([name, percent]) => [
        `--${name}`,
        `color-mix(in srgb, var(--fg) ${percent}%, var(--bg))`,
      ]),
    ),
    '--display': tokens.font.display,
    '--font': tokens.font.text,
    ...Object.fromEntries(
      Object.entries(tokens.size).map(([name, size]) => [`--size-${name}`, `${size}px`]),
    ),
    '--leading': String(tokens.lineHeight),
    '--border': `${tokens.border}px`,
  }
  const body = Object.entries(vars).map(([name, value]) => `${name}:${value}`)
  return `:root{${body.join(';')}}`
}

/** Runs before first paint. With nothing saved, or a broken value, the defaults stay. */
export const bootScript = `try{var v=JSON.parse(localStorage.getItem('${APPEARANCE_KEY}')).vars;for(var k in v)document.documentElement.style.setProperty(k,v[k])}catch(e){}`
