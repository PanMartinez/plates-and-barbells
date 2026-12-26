# Design: Amber Terminal

A monochrome computer terminal crossed with a 1970s spacecraft console. Flat, sharp and
text-driven. No rounded corners, decorative gradients, drop shadows, emoji or icon-heavy UI.
Every new screen follows this document.

## Where it lives

- `frontend/src/theme/tokens.ts`: the only place with colour values. Plain data, reusable by a
  mobile app.
- `frontend/src/theme/css.ts`: turns the tokens into CSS variables. `vite.config.ts` writes them
  into the head of `index.html`, with a small script that applies saved colours before first paint.
- `frontend/src/index.css`: maps the variables to Tailwind (`text-signal`, `bg-fg`, `text-hero`…).
- `frontend/src/ui/kit.tsx`: the shared components.

The built page has a Content-Security-Policy (`frontend/csp.ts`) that allows the inline boot script
and style by hash. Any other inline script or remote address is blocked.

## Tokens

| Variable | Default | Use |
|---|---|---|
| `--bg` | `#0d1013` | background |
| `--fg` | `#e9e4d6` | body text, borders, inactive controls |
| `--signal` | `#ffb000` | key numbers, progress, active row, primary action |
| `--on-signal` | computed | text on signal-coloured fills |
| `--font` | VT323 | bundled with the app (latin and latin-ext), so it works offline |

- Body 20px, line height 1.1, letter spacing 0.5px. UI text in capitals, through CSS only.
- Page title 48px, hero number 40px, secondary numbers 26px.
- Borders 2px solid `--fg`. Spacing on a 4px scale, 20px screen padding, 12px between blocks.

## Components

- **Page title:** 48px, ends with a `_` cursor in `--signal` that may blink slowly.
- **Header tag:** app name as an inverted chip.
- **Panel:** 2px border, 8-12px padding, small label on top.
- **Hero stat:** big number in `--signal` with a soft glow. Nothing else glows.
- **Progress bar:** 2px bordered track, 2px inner padding, 8px segments with 3px gaps.
- **Section header:** label left, count right, 2px dashed underline.
- **List row:** text left, value right, min height 26px (44px when it can be tapped).
  `[X]` done, `[>]` current (whole row in `--signal`), `[ ]` pending.
- **Primary button:** full width, 48px, signal fill, label in brackets, 8px hazard stripe above.
- **Bottom nav:** up to four equal bordered 48px buttons; the active one is inverted.
- **Input:** 2px border, `--bg` fill, signal focus border and caret.
- **Scanlines:** one fixed full-screen overlay that ignores pointer events.

## Appearance settings

A section in Settings, with a live preview, applied instantly and saved on the device:

1. Signal colour: Amber `#ffb000`, Green `#4dff88`, Orange `#ff6a3d`, Cyan `#5fd4c4`,
   Bone `#e9e4d6`, or a custom colour.
2. Text colour: Bone `#e9e4d6`, Green `#4dff88`, Amber `#ffb347`, Ice `#dfe9ff`.
3. Scanlines on/off and glow on/off.
4. Reset to default.

A custom colour below 4.5:1 contrast against `--bg` is blocked, and the measured ratio is shown.
`--on-signal` is computed from the signal colour.

## Rules

- No hard-coded colours in components.
- Touch targets at least 44px. Visible focus state in `--signal`.
- Respect `prefers-reduced-motion`: no blinking or flicker.
- The palette has no red or green. Errors are an inverted `[!]` line; completed items show `[X]`.
- Brackets and markers are hidden from screen readers. Text fields keep the case the user types.
- VT323 has no `✓` or `→`: use `[X]` and `>`.
- The bottom nav has its maximum of four: Today, History, Plans and Meals. Settings opens from
  the sync badge in the corner. The workout screen uses the nav's space for the rest
  timer and Finish button.
- Tailwind's default palette, type scale and radii are switched off in `index.css`, so only token
  sizes and colours work.
- `favicon.svg` is a static file: its colours are copied from the tokens by hand. After changing it,
  run `frontend/scripts/icons.sh` to redraw the PNG icons.
