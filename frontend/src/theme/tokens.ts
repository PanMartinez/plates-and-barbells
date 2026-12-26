/** Design tokens: plain data, so a future mobile app can import them. Sizes are in px. */
export const tokens = {
  color: {
    bg: '#0d1013',
    fg: '#e9e4d6',
    signal: '#ffb000',
    scanline: 'rgba(0, 0, 0, 0.22)',
  },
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
  font: "'VT323', monospace",
  size: { title: 48, hero: 40, secondary: 26, body: 20 },
  lineHeight: 1.1,
  letterSpacing: 0.5,
  border: 2,
  glow: 8,
} as const
