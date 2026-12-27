import { sentence } from '../lib/text'
import { NumberField, SelectField, TextField, Toggle } from '../ui/fields'
import { BackLink, BottomNav, Button, Choice, PageTitle, SectionHeader } from '../ui/kit'
import { emptyPlan, replaceAt, type Rules } from './draft'
import { exerciseOptions } from './library'
import { useEditor } from './PlanEditor'

export default function RulesEditor() {
  const { programId, plan, library, change } = useEditor()
  const rules: Rules = plan.rules ?? emptyPlan('').rules!
  const update = (part: Partial<Rules>) => change({ rules: { ...rules, ...part } })
  const deloads = rules.deload_weeks ?? []
  const overrides = rules.set_overrides ?? []
  const ladders = plan.ladders ?? []
  const pain = rules.pain_hold
  const options = exerciseOptions(library, plan)
  const groups = [...new Set(options.map((o) => o.group!))]
  const weeks = Array.from({ length: plan.weeks }, (_, i) => i + 1)

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-4">
      <BackLink to={`/plans/${programId}`}>Plan</BackLink>
      <PageTitle>Rules</PageTitle>

      <SectionHeader label="Progress" />
      <NumberField
        label="Reps in reserve"
        max={4}
        value={rules.target_rir ?? 2}
        onChange={(target_rir) => update({ target_rir })}
      />
      <NumberField
        label="Add to timed holds, s"
        max={120}
        value={rules.seconds_increment ?? 5}
        onChange={(seconds_increment) => update({ seconds_increment })}
      />

      <SectionHeader label="Stepping back" />
      <NumberField
        label="Misses in a row"
        min={1}
        max={10}
        value={rules.regression_after_sessions ?? 2}
        onChange={(regression_after_sessions) => update({ regression_after_sessions })}
      />
      <NumberField
        label="Weight cut, %"
        decimal
        min={0.5}
        max={50}
        step={0.5}
        value={rules.regression_pct ?? 7.5}
        onChange={(regression_pct) => update({ regression_pct })}
      />

      <SectionHeader label="Deload weeks" count={deloads.length} />
      <div className="grid grid-cols-6 gap-1" role="group" aria-label="Deload weeks">
        {weeks.map((week) => (
          <Choice
            key={week}
            compact
            selected={deloads.includes(week)}
            onClick={() =>
              update({
                deload_weeks: deloads.includes(week)
                  ? deloads.filter((w) => w !== week)
                  : [...deloads, week].sort((a, b) => a - b),
              })
            }
          >
            {week}
          </Choice>
        ))}
      </div>
      <NumberField
        label="Fewer sets"
        max={10}
        value={rules.deload_set_reduction ?? 1}
        onChange={(deload_set_reduction) => update({ deload_set_reduction })}
      />

      <SectionHeader label="Set changes" count={overrides.length} />
      <p>Another number of sets from a given week. If several match, the last one counts.</p>
      {overrides.map((o, i) => {
        const set = (part: Partial<typeof o>) =>
          update({ set_overrides: replaceAt(overrides, i, { ...o, ...part }) })
        const chosen = o.muscle_groups ?? []
        const named = o.exercises ?? []
        return (
          <section key={i} className="flex flex-col gap-3 frame p-3">
            <NumberField
              label="From week"
              min={1}
              max={plan.weeks}
              value={o.from_week}
              onChange={(from_week) => set({ from_week })}
            />
            <Toggle
              value={o.until_week != null}
              onChange={(on) => set({ until_week: on ? plan.weeks : null })}
            >
              Ends before the plan does
            </Toggle>
            {o.until_week != null && (
              <NumberField
                label="Last week"
                min={o.from_week}
                max={plan.weeks}
                value={o.until_week}
                onChange={(until_week) => set({ until_week })}
              />
            )}
            <NumberField
              label="Sets"
              min={1}
              max={20}
              value={o.sets}
              onChange={(sets) => set({ sets })}
            />
            <div className="grid grid-cols-2 gap-1" role="group" aria-label="Muscle groups">
              {groups.map((group) => (
                <Choice
                  key={group}
                  selected={chosen.includes(group)}
                  onClick={() =>
                    set({
                      muscle_groups: chosen.includes(group)
                        ? chosen.filter((g) => g !== group)
                        : [...chosen, group],
                    })
                  }
                >
                  {sentence(group)}
                </Choice>
              ))}
            </div>
            <SelectField
              label="Or single exercises"
              value=""
              options={[
                { value: '', label: 'Add an exercise' },
                ...options.filter((e) => !named.includes(e.value)),
              ]}
              onChange={(key) => key && set({ exercises: [...named, key] })}
            />
            {named.map((key) => (
              <Button key={key} onClick={() => set({ exercises: named.filter((k) => k !== key) })}>
                Remove {options.find((e) => e.value === key)?.label ?? key}
              </Button>
            ))}
            <Button onClick={() => update({ set_overrides: overrides.filter((_, j) => j !== i) })}>
              Remove set change
            </Button>
          </section>
        )
      })}
      <Button
        onClick={() =>
          update({
            set_overrides: [
              ...overrides,
              { from_week: 1, sets: 2, muscle_groups: [], exercises: [] },
            ],
          })
        }
      >
        Add set change
      </Button>

      <SectionHeader label="Pain rule (optional)" />
      {ladders.length === 0 ? (
        <p>The pain rule holds the load of a ladder. Add a ladder to use it.</p>
      ) : (
        <Toggle
          value={pain != null}
          onChange={(on) =>
            update({
              pain_hold: on
                ? {
                    applies_to_ladder: ladders[0]!.id,
                    during_session_above: 3,
                    next_morning_above: 0,
                    hold_weeks: 2,
                  }
                : null,
            })
          }
        >
          Hold the load after pain
        </Toggle>
      )}
      {pain && (
        <>
          <SelectField
            label="Ladder"
            value={pain.applies_to_ladder}
            options={ladders.map((l) => ({ value: l.id, label: l.name }))}
            onChange={(applies_to_ladder) => update({ pain_hold: { ...pain, applies_to_ladder } })}
          />
          <NumberField
            label="Session pain above"
            max={10}
            value={pain.during_session_above}
            onChange={(during_session_above) =>
              update({ pain_hold: { ...pain, during_session_above } })
            }
          />
          <Toggle
            value={pain.next_morning_above != null}
            onChange={(on) => update({ pain_hold: { ...pain, next_morning_above: on ? 0 : null } })}
          >
            Also use next-day pain
          </Toggle>
          {pain.next_morning_above != null && (
            <NumberField
              label="Next-day pain above"
              max={10}
              value={pain.next_morning_above}
              onChange={(next_morning_above) =>
                update({ pain_hold: { ...pain, next_morning_above } })
              }
            />
          )}
          <NumberField
            label="Weeks to hold"
            min={1}
            max={12}
            value={pain.hold_weeks}
            onChange={(hold_weeks) => update({ pain_hold: { ...pain, hold_weeks } })}
          />
        </>
      )}

      <AvoidField value={rules.avoid ?? []} onChange={(avoid) => update({ avoid })} />
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}

function AvoidField({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  return (
    <>
      <SectionHeader label="Left out on purpose" count={value.length} />
      {value.map((text, i) => (
        <div key={i} className="flex flex-col gap-2">
          <TextField
            label={`Exercise ${i + 1}`}
            value={text}
            onChange={(next) => onChange(replaceAt(value, i, next))}
          />
          <Button onClick={() => onChange(value.filter((_, j) => j !== i))}>Remove</Button>
        </div>
      ))}
      <Button onClick={() => onChange([...value, ''])}>+ Add</Button>
    </>
  )
}
