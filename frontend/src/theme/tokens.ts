/** Design tokens: plain data, so a future mobile app can import them. Sizes are in px. */
export const tokens = {
  color: {
    bg: '#0d1013',
    fg: '#e9e4d6',
    signal: '#ffb000',
    /** Drawn on the background, so text is never cut by a line. */
    scanline: 'color-mix(in srgb, var(--fg) 5%, transparent)',
  },
  /** Shades of the text colour on the background, in percent. They follow the user's choice. */
  shade: { soft: 78, line: 38, raised: 16, done: 8 },
  /** What the user can pick under Settings, Appearance. */
  presets: {
    signal: {
      Amber: '#ffb000',
      Green: '#4dff88',
      Orange: '#ff6a3d',
      Cyan: '#5fd4c4',
      Bone: '#e9e4d6',
    },
    fg: { Bone: '#e9e4d6', Green: '#4dff88', Amber: '#ffb347', Ice: '#dfe9ff' },
  },
  font: {
    /** Page titles and numbers only. */
    display: "'VT323', monospace",
    text: "'IBM Plex Mono', ui-monospace, monospace",
  },
  size: { title: 44, hero: 40, number: 28, heading: 20, long: 17, body: 16, label: 14 },
  lineHeight: 1.45,
  border: 1.5,
  glow: 10,
} as const
