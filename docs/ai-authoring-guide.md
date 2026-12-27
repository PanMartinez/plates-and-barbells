# Authoring guide for AI models

You are writing for Plates and Barbells, one person's gym log, training plan and weekly menu. This
guide has everything needed to write or change a **plan package** that imports on the first try,
and to propose targets for the next workout.

A plan package is one JSON object. There are two kinds:

- `training-plan`: exercises, ladders, workouts and the rules that decide how loads progress.
- `meal-plan`: recipes, which recipe is eaten when, a shopping list and prep sessions.

JSON Schemas, no login needed: `GET /schemas` on the app's API lists them. They are at
`/schemas/training-plan/v2.json` and `/schemas/meal-plan/v2.json`.

## How to change a plan

1. **Start from the current package.** Use the tool `get_program` or `get_meal_plan` (take the
   `package` part of the answer), or ask the user for an export. Never rebuild a plan from memory.
2. **Edit it.** Keep every `id` that already exists. Send the complete package, not a fragment:
   what you leave out is removed from the plan.
3. **Validate.** Use `validate_plan_package`, or ask the user to paste the package under
   Plans > Import. Every error names a field, such as `workouts[0].items[2].reps`, and says how to
   fix it. Fix them all and validate again. Read the warnings too.
4. **Tell the user** what the preview says will change.
5. **Import** with `import_plan_package`. It takes effect at once.

What an import does:

- A package whose `id` exists **updates** that plan. A new `id` creates a new plan. With
  `mode: "copy"` an existing plan is left alone and a copy gets a new id.
- Logged workouts are never deleted. Neither are exercises or recipes missing from the package.
- Exercises and recipes belong to a library shared by all plans. They are matched by `id`, then by
  name. Changing one in a package changes it everywhere.
- Targets and ladder progress are kept, as long as workout and item ids stay the same.
- Importing a meal plan over an existing one replaces the shopping items added by hand.
- A plan becomes the active one only if nothing is active, it already was, or `activate` is true.

## Conventions

- **Ids** are snake_case: lowercase letters, digits and `_`, at most 64 characters, for example
  `incline_db_press`. They are permanent. To rename something, change its `name`.
- **Unknown fields are errors.** Do not add fields that are not listed here.
- **Weights** are in the plan's `units`, `kg` or `lb`. A dumbbell weight is for one dumbbell.
- **Weekdays** are `mon`, `tue`, `wed`, `thu`, `fri`, `sat`, `sun`.
- **Dates** are `YYYY-MM-DD`.
- **RIR** is reps in reserve: how many more reps were possible. 0 is failure, 4 means 4 or more.
- **Per-side work:** set `unilateral: true` on the exercise and `per_side: true` on the item. Reps
  and seconds are then for each side.
- **Timed work:** the exercise has `tracking: "time"` and the item has `seconds` instead of `reps`.
- **Bodyweight work:** `tracking: "bodyweight_reps"` with `increment: 0`. If load can be added
  (vest, plate, band), set `loadable: true` and an `increment` above 0.
- **Alternatives** are exercise ids the user may swap in when a machine is taken. They must be in
  the package's `exercises` and be measured the same way.
- **Ladders** are for one slot whose exercise gets harder over the plan. Define the ladder once
  under `ladders`, then give the item `ladder` instead of `exercise`.
- **Nutrition and ingredients** are for one serving.

## Training plan

### training-plan

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `format` | `"training-plan"` | yes | | Always this text. |
| `version` | `2` | yes | | Always 2. |
| `id` | id | yes | | Identifies the plan. The same id updates it. |
| `name` | text, max 200 | yes | | |
| `description` | text, max 2000 | no | | |
| `start_date` | date | yes | | First day of week 1, usually a Monday. |
| `weeks` | 1-104 | yes | | Length of the plan. |
| `units` | `kg` or `lb` | no | `kg` | Unit of every weight. |
| `rules` | object | no | all defaults | See rules. |
| `warmup` | list | no | empty | Ticked off before the first set. See warmup. |
| `exercises` | list, 1 or more | yes | | Every exercise the plan refers to. |
| `ladders` | list | no | empty | |
| `workouts` | list, 1 or more | yes | | |

### rules

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `target_rir` | 0-4 | no | `2` | Reps to keep in reserve. An item's `rir` overrides it. |
| `progression` | `"double"` | no | `double` | The only method. See "How targets progress". |
| `deload_weeks` | list of weeks | no | empty | Easy weeks: fewer sets, same load, no increase. |
| `deload_set_reduction` | 0-10 | no | `1` | Sets taken off each item in a deload week. At least 1 set stays. |
| `set_overrides` | list | no | empty | Another number of sets from some week on. |
| `pain_hold` | object | no | none | Optional add-on: holds one ladder's load after pain. |
| `regression_pct` | above 0, to 50 | no | `7.5` | Percent taken off the load after repeated misses. |
| `regression_after_sessions` | 1-10 | no | `2` | Missed sessions in a row before that happens. |
| `seconds_increment` | 0-120 | no | `5` | Seconds added to a completed timed hold. |
| `avoid` | list of texts | no | empty | Exercises left out on purpose. Never program them. |

### rules.set_overrides

Give `muscle_groups`, `exercises` or both. If several match, the last one in the list wins.

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `from_week` | week | yes | | First week it applies. |
| `until_week` | week | no | to the end | Last week it applies. |
| `muscle_groups` | list of groups | no | empty | Matches the exercise's `muscle_group`. |
| `exercises` | list of ids | no | empty | |
| `sets` | 1-20 | yes | | Sets while it applies. |

### rules.pain_hold

Leave this out unless the user asks for it: no plan has a pain rule by default, and none is tied to a
body part. It uses the optional pain score of the workout report, from 0 to 10. The next-day question
is asked only if `next_morning_above` is set. Pains and injuries themselves are kept in a separate
log, not in the plan: read it with `get_pain_log`.

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `applies_to_ladder` | ladder id | yes | | Every exercise in this ladder is held. |
| `during_session_above` | 0-10 | yes | | Hold if pain in the workout is **above** this. |
| `next_morning_above` | 0-10 | no | ignored | Hold if pain the next day is **above** this. |
| `hold_weeks` | 1-12 | yes | | How many weeks the load stays. |

### warmup

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `name` | text | yes | | |
| `prescription` | text | no | | For example `2 x 15`. |

### exercises

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `id` | id | yes | | |
| `name` | text, max 200 | yes | | |
| `muscle_group` | id | yes | | Use a few groups consistently: `chest`, `back`, `legs`, `shoulders`, `arms`, `core`. |
| `equipment` | id | yes | | `barbell`, `dumbbell`, `cable`, `machine`, `bodyweight`... |
| `tracking` | `weight_reps`, `bodyweight_reps` or `time` | yes | | How a set is logged. |
| `unilateral` | true or false | no | `false` | Done one side at a time. |
| `increment` | 0-50 | no | `0` | Smallest load step the equipment allows. Needed for progress with weights. |
| `loadable` | true or false | no | `false` | A bodyweight exercise that can take added load. |
| `note` | text | no | | |
| `garmin_category` | text | no | | Leave out. |
| `garmin_name` | text | no | | Leave out. |

### ladders

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `id` | id | yes | | |
| `name` | text | yes | | |
| `advance` | `"manual"` | no | `manual` | The app suggests a move, the user confirms it. |
| `note` | text | no | | |
| `stages` | list, 1 or more | yes | | From easiest to hardest. |

### ladders.stages

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `stage` | number | yes | | 1, 2, 3... without gaps. |
| `earliest_week` | week | no | `1` | The stage is not offered before this week. |
| `exercise` | exercise id | yes | | |
| `optional` | true or false | no | `false` | |
| `note` | text | no | | |

### workouts

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `id` | id | yes | | |
| `name` | text | yes | | |
| `weekday` | weekday | no | | Suggested day. |
| `optional` | true or false | no | `false` | A missed optional workout is not offered again. |
| `items` | list, 1 or more | yes | | In the order they are done. |

### workouts.items

Give exactly one of `exercise` and `ladder`, and exactly one of `reps` and `seconds`.

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `id` | id | no | the exercise or ladder id | Identifies the slot. If you replace a slot's exercise and want to keep its place, keep the id. |
| `exercise` | exercise id | no | | |
| `ladder` | ladder id | no | | |
| `sets` | 1-20 | yes | | Working sets. |
| `reps` | `[low, high]` | no | | Rep range, 1-100. `[10, 10]` is a fixed count. |
| `seconds` | 1-3600 | no | | For timed exercises. |
| `rest_seconds` | 0-900 | no | `120` | Rest after each set, in seconds. Starts the rest timer. 0 means no timer. |
| `rir` | 0-4 | no | `rules.target_rir` | |
| `per_side` | true or false | no | `false` | |
| `alternatives` | list of exercise ids | no | empty | |
| `note` | text | no | | A short cue, shown in the gym. |

There is no rest setting for the whole plan or the app, so give every item its own `rest_seconds`:

- 150-240 for heavy compound lifts and low reps, such as squats and deadlifts.
- 90-120 for other compound lifts, such as presses, rows and pulldowns.
- 45-75 for isolation work, calves, core and timed holds.

For a ladder, choose a rest that fits its hardest stage. A swapped-in alternative keeps the slot's
rest. When you change an older plan where every item has 120, propose values that fit.

### How targets progress

After each workout the app proposes the next target for every item. It applies the first rule that
fits, using the last workout that was not a deload:

1. **Pain hold**, if the plan has `rules.pain_hold`. While a hold is active, that ladder's load stays, and the app suggests going back
   one stage.
2. **Deload week.** Same load, fewer sets, no increase.
3. **Regression.** If more than half of the sets fell below the bottom of the rep range in
   `regression_after_sessions` workouts running, the load drops by `regression_pct`, by at least
   one `increment`. After fewer misses it stays.
4. **No failure.** If any set was at RIR 0, nothing goes up.
5. **More reps.** If a set was below the top of the range, the load stays and the aim is one more
   rep.
6. **All sets, with reps in reserve.** If sets were left out, or one was below `target_rir`, the
   target repeats.
7. **Increase.** Every set at the top of the range: one `increment` more and back to the bottom of
   the range. Timed holds grow by `seconds_increment`.

Reps never go past the top of the range. A bodyweight exercise at the top needs added load, the
next ladder stage or another exercise. The first time an exercise is done sets its starting weight,
so plans do not contain weights.

So: a narrow range (`[5, 6]`) adds load often and a wide one (`[10, 15]`) rarely. An `increment`
that is too big for the exercise stalls it. A higher `target_rir` makes progress slower and safer.

### Example

```json training-plan
{
  "format": "training-plan",
  "version": 2,
  "id": "two_day_basics",
  "name": "Two-day basics",
  "start_date": "2027-01-04",
  "weeks": 8,
  "units": "kg",
  "rules": {
    "target_rir": 2,
    "deload_weeks": [5],
    "set_overrides": [{ "from_week": 6, "muscle_groups": ["legs"], "sets": 2 }]
  },
  "warmup": [{ "name": "Band pull-aparts", "prescription": "2 x 15" }],
  "exercises": [
    { "id": "push_up", "name": "Push-up", "muscle_group": "chest", "equipment": "bodyweight", "tracking": "bodyweight_reps" },
    { "id": "flat_db_press", "name": "Flat dumbbell press", "muscle_group": "chest", "equipment": "dumbbell", "tracking": "weight_reps", "increment": 2 },
    { "id": "goblet_squat", "name": "Goblet squat", "muscle_group": "legs", "equipment": "dumbbell", "tracking": "weight_reps", "increment": 2 },
    { "id": "leg_press", "name": "Leg press", "muscle_group": "legs", "equipment": "machine", "tracking": "weight_reps", "increment": 5 },
    { "id": "one_arm_db_row", "name": "One-arm dumbbell row", "muscle_group": "back", "equipment": "dumbbell", "tracking": "weight_reps", "increment": 2, "unilateral": true },
    { "id": "side_plank", "name": "Side plank", "muscle_group": "core", "equipment": "bodyweight", "tracking": "time", "unilateral": true }
  ],
  "ladders": [
    {
      "id": "press",
      "name": "Pressing ladder",
      "stages": [
        { "stage": 1, "exercise": "push_up" },
        { "stage": 2, "earliest_week": 4, "exercise": "flat_db_press" }
      ]
    }
  ],
  "workouts": [
    {
      "id": "day_a",
      "name": "Day A",
      "weekday": "mon",
      "items": [
        { "ladder": "press", "sets": 3, "reps": [8, 12], "rest_seconds": 120 },
        { "exercise": "goblet_squat", "sets": 3, "reps": [8, 12], "rest_seconds": 150, "alternatives": ["leg_press"] }
      ]
    },
    {
      "id": "day_b",
      "name": "Day B",
      "weekday": "thu",
      "items": [
        { "exercise": "one_arm_db_row", "sets": 3, "reps": [8, 12], "rest_seconds": 90, "per_side": true },
        { "exercise": "side_plank", "sets": 2, "seconds": 30, "rest_seconds": 45, "per_side": true, "note": "Hips high" }
      ]
    }
  ]
}
```

## Meal plan

### meal-plan

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `format` | `"meal-plan"` | yes | | Always this text. |
| `version` | `2` | yes | | Always 2. |
| `id` | id | yes | | Identifies the plan. The same id updates it. |
| `name` | text, max 200 | yes | | |
| `description` | text, max 2000 | no | | |
| `daily_targets` | object | no | none | What each day should add up to. |
| `recipes` | list | no | empty | Every recipe the menu uses. |
| `days` | list | no | empty | The weekly menu. |
| `shopping_list` | list | no | empty | |
| `prep_sessions` | list | no | empty | Batch cooking. |
| `notes` | list of texts | no | empty | |

### daily_targets

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `kcal` | 0-10000 | no | | |
| `protein_g` | 0-10000 | no | | |
| `carbs_g` | 0-10000 | no | | |
| `fat_g` | 0-10000 | no | | |

### recipes

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `id` | id | yes | | |
| `name` | text, max 200 | yes | | |
| `minutes` | 0-1440 | no | `0` | Time to make it. |
| `servings` | 1-50 | no | `1` | How many servings one batch makes. |
| `nutrition` | object | yes | | For one serving. |
| `ingredients` | list | no | empty | For one serving. |
| `steps` | list of texts | no | empty | One action each, in order. |

### recipes.nutrition

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `kcal` | 0-10000 | yes | | |
| `protein_g` | 0-10000 | yes | | |
| `carbs_g` | 0-10000 | yes | | |
| `fat_g` | 0-10000 | yes | | |

### recipes.ingredients

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `name` | text | yes | | |
| `amount` | above 0 | yes | | For one serving. |
| `unit` | text, max 32 | yes | | `g`, `ml`, `pc`, `slice`, `can`... Units are never converted, so use one unit per ingredient. |
| `note` | text | no | | |
| `pantry` | true or false | no | `false` | Normally already at home. |
| `shopping_item` | text | no | the ingredient's name | Name of the shopping item it is bought as, if that differs. |

### days

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `day` | weekday | yes | | Each day at most once. |
| `meals` | list | yes | | In the order they are eaten. |

### days.meals

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `slot` | id | yes | | `breakfast`, `lunch`, `snack`, `dinner`... |
| `recipe` | recipe id | yes | | |
| `servings` | above 0, to 20 | no | `1` | How many servings are eaten. |

### shopping_list

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `name` | text | yes | | |
| `amount` | above 0 | no | | |
| `unit` | text, max 32 | no | | |
| `section` | text | no | `Other` | Store section, used for grouping. |
| `note` | text | no | | |
| `pantry` | true or false | no | `false` | |

These count as items the user added by hand. The app can add up the menu's ingredients by itself
("Rebuild from menu"), so list only what the user asked for or buys under another name.

### prep_sessions

| Field | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `day` | weekday | yes | | |
| `title` | text | yes | | |
| `minutes` | 0-1440 | no | | |
| `steps` | list of texts, 1 or more | yes | | Shown as a checklist. |

### Example

```json meal-plan
{
  "format": "meal-plan",
  "version": 2,
  "id": "simple_week",
  "name": "Simple week",
  "daily_targets": { "kcal": 1400, "protein_g": 100 },
  "recipes": [
    {
      "id": "skyr_oats",
      "name": "Skyr oats",
      "minutes": 3,
      "nutrition": { "kcal": 600, "protein_g": 45, "carbs_g": 85, "fat_g": 8 },
      "ingredients": [
        { "name": "Rolled oats", "amount": 80, "unit": "g" },
        { "name": "Skyr", "amount": 300, "unit": "g" }
      ],
      "steps": ["Pour hot water over the oats.", "Stir in the skyr."]
    },
    {
      "id": "chicken_rice",
      "name": "Chicken and rice",
      "minutes": 25,
      "nutrition": { "kcal": 730, "protein_g": 57, "carbs_g": 88, "fat_g": 14 },
      "ingredients": [
        { "name": "Chicken breast", "amount": 200, "unit": "g" },
        { "name": "Rice", "amount": 100, "unit": "g", "shopping_item": "Rice in bags" },
        { "name": "Olive oil", "amount": 5, "unit": "ml", "pantry": true }
      ],
      "steps": ["Boil the rice.", "Fry the chicken and serve."]
    }
  ],
  "days": [
    {
      "day": "mon",
      "meals": [
        { "slot": "breakfast", "recipe": "skyr_oats" },
        { "slot": "dinner", "recipe": "chicken_rice" }
      ]
    }
  ],
  "shopping_list": [
    { "name": "Rice in bags", "amount": 1, "unit": "box", "section": "Dry goods" }
  ],
  "prep_sessions": [
    { "day": "sun", "title": "Cook rice for two days", "minutes": 20, "steps": ["Boil 2 bags.", "Cool and refrigerate."] }
  ]
}
```

## Proposing the next targets

After a workout you may adjust what the app proposes for that workout's next time. Use
`get_proposed_targets` and `set_next_targets`, or answer with this JSON if you have no tools:

```json targets
{
  "workout": "day_a",
  "targets": [
    { "item": "goblet_squat", "weight": 22, "sets": 3, "reps": 8, "reason": "All sets reached 12 with 2 or more in reserve." },
    { "item": "press", "sets": 3, "reps": 10, "reason": "Effort was high, so one rep more is enough." }
  ],
  "note": "Good session. Keep the same pace next time."
}
```

| Field | Meaning |
|---|---|
| `workout` | The workout's id. |
| `targets` | Only the items you would change. |
| `targets[].item` | The item's id, as in `get_proposed_targets`. For a ladder that is usually the ladder's id. |
| `targets[].exercise` | Only to swap: another exercise from the library, for the next time only. It must be measured the same way. For a permanent change, edit the plan. |
| `targets[].weight` | In the plan's units, on a step of the exercise's `increment`. For a bodyweight exercise it is the added load. Leave it out if there is none. |
| `targets[].sets` | Working sets. |
| `targets[].reps` | Inside the item's rep range. Or `seconds` for a timed item. |
| `targets[].reason` | Why, in one or two plain sentences. The user reads it in the gym. |
| `note` | Optional short analysis, kept with the workout. With tools, use `add_note`. |

How to judge a workout:

- The app's own proposal already follows the rules above. Change it only when the report, the
  history or the reps in reserve say something the rules cannot see.
- Respect pain. Look at the user's pain log (`get_pain_log`, or `pain_log` in the pasted data): the
  app never acts on it, so you decide whether an open entry matters for an exercise. During a pain hold do not raise that ladder's load. With pain, poor sleep or a
  hard effort, repeat or reduce rather than add.
- Do not raise anything in a deload week.
- You decide how fast timed holds grow, from the effort and the reports. The rules only add a
  fixed step.
- Never propose an exercise listed in `rules.avoid`.
- Ladder stages are moved by the user. You may recommend a move in your answer.

The user confirms every target in the app. Until then nothing changes.

## Common mistakes

- Sending only the changed part of a package. Send all of it.
- Changing an `id` to rename something. That creates a new thing and loses its targets.
- Referring to an exercise, ladder or recipe that is not defined in the same package.
- Giving an item both `exercise` and `ladder`, or both `reps` and `seconds`, or neither.
- Writing `reps` as `"8-12"` or `8`. It is a list of two numbers: `[8, 12]`.
- Using `seconds` with an exercise tracked by reps, or `reps` with `tracking: "time"`.
- Leaving `rest_seconds` out, so that a heavy squat and a curl get the same rest.
- Leaving `increment` out for a `weight_reps` exercise. Its load then never goes up.
- Setting `per_side` on an item whose exercise is not `unilateral`.
- Using a week after the last one in `deload_weeks`, `earliest_week` or `from_week`.
- Adding weights to a plan. They come from the log, not from the package.
- Writing amounts or nutrition for the whole batch. Both are for one serving.
- Wrapping the JSON in comments or trailing commas. It must be plain JSON.
