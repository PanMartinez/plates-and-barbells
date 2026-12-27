# Design: Amber Terminal, readable

A monochrome computer terminal crossed with a 1970s spacecraft console. Flat, sharp and
text-driven. No rounded corners, decorative gradients, drop shadows, emoji or icon-heavy UI.
Every new screen follows this document.

The first version set everything in the VT323 pixel font, in capitals, inside equal bright boxes.
It looked right and read badly. The terminal look now comes from titles, numbers, colour and
scanlines, and everything meant to be read is set for reading.

## Principles

1. **Pixel font for titles and numbers only.** Everything else is IBM Plex Mono in sentence case.
2. **Boxes follow their text.** Sentences get larger type, looser lines and more padding than labels
   and values, and the box grows to fit. Never cut text off or hide it behind an ellipsis.
3. **One thing stands out.** Ordinary boxes have a quiet border. The box that matters now has a
   bright one, and a filled signal colour means "now" or "the main action", nothing else.
4. **Nothing crosses the text.** Scanlines lie on the background, behind it.
5. **Words over codes.** "2 in reserve", "4 of 20 sets done", "80 kg: 8, 8, 7"; not "RIR 2", "4/20"
   or dots between values.

## Where it lives

- `frontend/src/theme/tokens.ts`: the only place with colour values. Plain data, reusable by a
  mobile app.
- `frontend/src/theme/css.ts`: turns the tokens into CSS variables. `vite.config.ts` writes them
  into the head of `index.html`, with a small script that applies saved colours before first paint.
- `frontend/src/index.css`: maps the variables to Tailwind (`text-signal`, `bg-raised`, `text-long`…)
  and defines the three borders.
- `frontend/src/ui/kit.tsx`: the shared components. `ui/ScreenHeader.tsx` is the top of every main
  screen.
- `frontend/src/workout/`: the training view (`WorkoutPage`, `ExerciseCard`, `SetTable`,
  `RestTimer`).

The built page has a Content-Security-Policy (`frontend/csp.ts`) that allows the inline boot script
and style by hash. Any other inline script or remote address is blocked.

## Tokens

| Variable | Default | Use |
|---|---|---|
| `--bg` | `#0d1013` | background |
| `--fg` | `#e9e4d6` | text, the bright border, selected controls |
| `--signal` | `#ffb000` | key numbers, progress, the current set, the main action |
| `--on-signal` | computed | text on signal-coloured fills |
| `--soft` | 78% text colour | labels, secondary details, things that are finished |
| `--line` | 38% text colour | ordinary borders and table lines |
| `--raised` | 16% text colour | stepper buttons, progress tracks, list lines |
| `--done` | 8% text colour | rows of logged sets |
| `--display` | VT323 | page titles and numbers |
| `--font` | IBM Plex Mono, 400 and 600 | everything else |

The four shades are mixed from the text colour, so they follow the user's choice. Both fonts are
bundled as files (latin and latin-ext) with their licences in `theme/fonts`, so they work offline.

| Size | px | Line height | Use |
|---|---|---|---|
| `text-title` | 44 | 1.1 | page title, VT323 |
| `text-hero` | 40 | 1 | main number, stepper value, rest clock, VT323 |
| `text-number` | 28 | 1.1 | targets, exercise numbers, VT323 |
| `text-heading` | 20 | 1.25 | headings and main buttons (600), set table |
| `text-long` | 17 | 1.55 | sentences: reasons, notes, instructions |
| `text-body` | 16 | 1.45 | default; also the smallest size iOS does not zoom in text fields |
| `text-label` | 14 | 1.4 | short labels and details, never sentences that must be read |

Borders: `frame` is 1.5px `--line`, `frame-strong` 2px `--fg` for the box that matters now, and
`frame-signal` 2px `--signal` for something being edited or waiting for an answer. Spacing is on a
4px scale, with 16px screen padding and 16px between blocks (8px between exercises).

## Components

- **Screen header:** title left, Settings button right. Below it, sync trouble only: nothing is
  shown while everything is saved.
- **Panel:** `frame`, 14px padding, with a small label or a heading and at most one action beside
  it. `long` is for sentences: 17px text and 16-20px padding. `strong` uses `frame-strong`.
- **Hero stat:** big number in `--signal` with a soft glow. Only this and the rest clock glow.
- **Progress bar:** 10px, solid signal on a `--raised` track.
- **Section header:** heading left, count right in `--soft`.
- **List row:** text left, value right in `--soft`, thin line below, 48px when it can be tapped.
  `[X]` done (dimmed), `[>]` current (in `--signal`), `[ ]` still to tick. Rows that only open
  something have no marker. Records, such as past workouts, are not dimmed (`bright`).
- **Primary button:** full width, 56px, signal fill, heading type. One in view at a time, apart
  from an open editor's own.
- **Button and choice:** 48px, `frame` on `--bg`. A selected choice is inverted.
- **Stepper:** label above, 44x56px `--raised` buttons, the number in 40px VT323 between them.
- **Text field:** `frame`, `--bg` fill, signal focus border and caret. Multi-line fields grow with
  their text.
- **Bottom nav:** four equal 60px columns under one line; the active one is inverted.
- **Scanlines:** thin lines in 5% text colour on the page background. Boxes and buttons with their
  own fill cover them.

## Training view

- **One exercise is open.** It has the bright border. The others are single 64px lines with their
  number, name, target and progress; tapping one opens it. Finished ones lose their border and are
  dimmed.
- **Sets are a table:** Set, Weight (Added for loadable bodyweight work, left out for plain
  bodyweight), Reps or Seconds, In reserve. Logged rows have the `--done` fill, sets to do are
  `--soft`, and only the current set is filled with the signal colour.
- **Controls sit under the table:** steppers and "Log set 2". After logging, the reps in reserve
  question takes their place until it is answered or skipped. Tapping a logged set brings the same
  controls back to correct or delete it.
- **Reading comes last:** the target and its reason, last time, and the note, as long text.
- **It moves on by itself.** When the last set is logged and its question answered, the next
  unfinished exercise opens and scrolls into view. An exercise started out of order stays open
  until it is finished. The rule is `currentItemId` in `workout/state.ts`.
- **The rest timer** is fixed at the bottom, and only there while resting. Its length comes from the
  plan, for each exercise, and is shown under the prescription. Finish workout is at the
  end of the list. Close leaves the workout running.

## Appearance settings

The first section in Settings, with a live preview, applied instantly and saved on the device:

1. Signal colour: Amber `#ffb000`, Green `#4dff88`, Orange `#ff6a3d`, Cyan `#5fd4c4`,
   Bone `#e9e4d6`, or a custom colour.
2. Text colour: Bone `#e9e4d6`, Green `#4dff88`, Amber `#ffb347`, Ice `#dfe9ff`.
3. Scanlines on/off and glow on/off.
4. Reset to default.

A custom colour below 4.5:1 contrast against `--bg` is blocked, and the measured ratio is shown.
`--on-signal` is computed from the signal colour. The device stores the computed variables too, for the
boot script; `refreshAppearance` rewrites them on start, so changed tokens reach saved choices.

## Rules

- No hard-coded colours in components.
- Touch targets at least 44px. Visible focus state in `--signal`.
- Respect `prefers-reduced-motion`: no blinking or flicker.
- The palette has no red or green. Errors are an inverted `[!]` line; completed items show `[X]`
  or "Done".
- Markers are hidden from screen readers. A set's row is read as a sentence.
- Sentence case everywhere. Keys and lower-case words from data go through `sentence()` in
  `lib/text.ts`.
- Layouts hold at 320px wide without clipping or sideways scrolling.
- The bundled fonts have no `✓` or `→`: use `[X]` and `>`.
- The bottom nav has its maximum of four: Today, History, Plans and Meals. Settings opens from
  the screen header. The workout screen has no nav: the rest timer uses its space.
- Tailwind's default palette, type scale and radii are switched off in `index.css`, so only token
  sizes and colours work.
- `favicon.svg` is a static file: its colours are copied from the tokens by hand. After changing it,
  run `frontend/scripts/icons.sh` to redraw the PNG icons.
