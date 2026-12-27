/** What Claude is asked. The user edits the first part; the app adds how to answer. */

const CONNECTED_KEY = 'plates.claudeConnected'
const PROMPT_KEY = 'plates.claudePrompt'

export const DEFAULT_PROMPT = `Analyse my workout "{workout}" from {date}.
Compare it with my earlier sessions and with the rules of my plan. Take pain, sleep, effort and reps in reserve into account.
Change a next target only if you have a reason that the rules cannot see. For timed holds, decide how many seconds to add.
Keep the explanation short.`

export const PLACEHOLDERS = ['{workout}', '{date}'] as const

/** Whether the user has added this app to Claude as a connector. */
export function getConnected(): boolean {
  return localStorage.getItem(CONNECTED_KEY) === 'yes'
}

export function setConnected(value: boolean): void {
  localStorage.setItem(CONNECTED_KEY, value ? 'yes' : 'no')
}

export function getPrompt(): string {
  return localStorage.getItem(PROMPT_KEY) || DEFAULT_PROMPT
}

/** An empty prompt goes back to the default. */
export function setPrompt(text: string): void {
  if (text.trim() && text !== DEFAULT_PROMPT) localStorage.setItem(PROMPT_KEY, text)
  else localStorage.removeItem(PROMPT_KEY)
}

export type Subject = { sessionId: string; workout: string; startedAt: string }

function question(template: string, subject: Subject): string {
  const date = new Date(subject.startedAt).toLocaleDateString('en-CA') // 2027-01-04
  return template.replaceAll('{workout}', subject.workout).replaceAll('{date}', date).trim()
}

/** For Claude with the connector: it reads the log and writes the targets itself. */
export function connectorPrompt(template: string, subject: Subject): string {
  return `${question(template, subject)}

Use the Plates and Barbells connector:
1. Read the workout with get_workout, session_id ${subject.sessionId}.
2. Read get_program for the rules and get_proposed_targets for that workout, and get_pain_log for pains and injuries.
3. Save your changes with set_next_targets, with a reason for each. I confirm them in the app.
4. Save a short analysis with add_note, for the same session_id.`
}

/** For Claude without the connector: everything is in the text, and the answer is pasted back. */
export function pastePrompt(template: string, subject: Subject, data: unknown): string {
  return `${question(template, subject)}

The data is at the end. "next_time" holds the targets the app proposes, "rules" the rules of the plan, "pain_log" the pains and injuries I have now. rir is reps in reserve; 4 means 4 or more.

End your answer with one JSON block in exactly this form. List only the items you would change.
{"workout": "<next_time.workout>", "targets": [{"item": "<item>", "weight": 60, "sets": 3, "reps": 8, "reason": "<why, in one sentence>"}], "note": "<short analysis>"}
- Reps stay inside the item's "plan.reps" range. For a timed item give "seconds" instead of "reps".
- Leave "weight" out for an exercise without load.
- To swap an exercise for the next time only, add "exercise" with an id from "exercise_library".
- Do not raise a load in a deload week or during a "pain_hold", and never use an exercise listed in "rules.avoid".

DATA:
${JSON.stringify(data)}`
}

export const CLAUDE_URL = 'https://claude.ai/new'

export function claudeLink(prompt?: string): string {
  return prompt ? `${CLAUDE_URL}?q=${encodeURIComponent(prompt)}` : CLAUDE_URL
}

/** The JSON object in Claude's answer, whatever text or code fence is around it. */
export function findAnswer(text: string): Record<string, unknown> | null {
  // Try the outermost braces from each opening one: prose may contain braces too.
  const end = text.lastIndexOf('}')
  for (let start = text.indexOf('{'); start !== -1 && start < end;) {
    try {
      const value: unknown = JSON.parse(text.slice(start, end + 1))
      if (typeof value === 'object' && value !== null && !Array.isArray(value))
        return value as Record<string, unknown>
    } catch {
      // Not the start of the answer.
    }
    start = text.indexOf('{', start + 1)
  }
  return null
}
