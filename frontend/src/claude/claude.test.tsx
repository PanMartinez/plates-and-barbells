import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, expect, it, vi } from 'vitest'
import { exercise } from '../workout/fixtures'
import AnalyzePanel from './AnalyzePanel'
import AnswerPage from './AnswerPage'
import {
  DEFAULT_PROMPT,
  claudeLink,
  findAnswer,
  getPrompt,
  setConnected,
  setPrompt,
} from './prompt'
import TokenSettings from './TokenSettings'

const server = vi.hoisted(() => {
  const handler: { respond: (request: Request) => Promise<Response> } = {
    respond: () => Promise.reject(new Error('not set')),
  }
  globalThis.fetch = (input) => handler.respond(input as Request)
  return handler
})

const subject = { sessionId: 's1', workout: 'Gym A', startedAt: '2027-01-04T17:00:00Z' }

function open(path: string, element: React.ReactNode) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/" element={element} />
          <Route path="/history/:sessionId/answer" element={<AnswerPage />} />
          <Route path="/targets/:templateId" element={<p>Targets page</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => localStorage.clear())

it('opens Claude with the question when the connector is set up, and copies it', async () => {
  const user = userEvent.setup()
  setConnected(true)
  setPrompt('Look at {workout} of {date}.')
  open('/', <AnalyzePanel {...subject} />)
  const link = screen.getByRole('link', { name: 'Analyze with Claude' })
  const prompt = new URL(link.getAttribute('href')!).searchParams.get('q')!
  expect(prompt).toContain('Look at Gym A of 2027-01-04.')
  expect(prompt).toContain('session_id s1')
  await user.click(link)
  expect(await navigator.clipboard.readText()).toBe(prompt)
  expect(screen.queryByRole('button', { name: 'Paste the answer' })).toBeNull()
})

it('copies the whole workout when there is no connector', async () => {
  const user = userEvent.setup()
  server.respond = async () => Response.json({ data: { workout: { week: 3 } } })
  open('/', <AnalyzePanel {...subject} />)
  const link = await screen.findByRole('link', { name: 'Analyze with Claude' })
  expect(link).toHaveAttribute('href', 'https://claude.ai/new')
  await user.click(link)
  expect(await navigator.clipboard.readText()).toContain('{"workout":{"week":3}}')
  expect(screen.getByRole('button', { name: 'Paste the answer' })).toBeInTheDocument()
})

it('keeps the default prompt until it is changed', () => {
  setPrompt('Mine')
  expect(getPrompt()).toBe('Mine')
  setPrompt('  ')
  expect(getPrompt()).toBe(DEFAULT_PROMPT)
  // Short enough for any browser, even with long names.
  expect(claudeLink(DEFAULT_PROMPT).length).toBeLessThan(1000)
})

it.each([
  ['plain JSON', '{"workout": "a"}'],
  ['a code fence', 'Here you go:\n```json\n{"workout": "a"}\n```\nGood luck!'],
  ['braces in the text', 'For the set {8, 8} I suggest: {"workout": "a"}'],
])('finds the answer in %s', (_, text) => {
  expect(findAnswer(text)).toEqual({ workout: 'a' })
})

it('finds no answer in plain text', () => {
  expect(findAnswer('Keep going!')).toBeNull()
})

it('shows what an answer changes and applies it only when confirmed', async () => {
  const calls: string[] = []
  const answer = { workout: 'gym_a', targets: [] }
  server.respond = async (request) => {
    calls.push(new URL(request.url).pathname)
    expect(await request.json()).toEqual(answer)
    if (!request.url.endsWith('/check')) return new Response(null, { status: 204 })
    const row = exercise()
    return Response.json({
      valid: true,
      errors: [],
      template: { id: 'tpl-a', key: 'gym_a', name: 'Gym A', weekday: null, optional: false },
      units: 'kg',
      note: 'Rest more.',
      changes: [
        {
          item_id: 'i1',
          item: 'row',
          current: { weight: 62.5, sets: 3, reps: 8 },
          current_exercise: row,
          new: { item: 'row', weight: 60, sets: 3, reps: 10, reason: 'Poor sleep.' },
          new_exercise: row,
        },
      ],
    })
  }
  open('/history/s1/answer', null)
  await userEvent.click(screen.getByLabelText('Answer'))
  await userEvent.paste(JSON.stringify(answer))
  await userEvent.click(screen.getByRole('button', { name: 'Check' }))
  expect(await screen.findByText('Now: 3 × 8 at 62.5 kg')).toBeInTheDocument()
  expect(screen.getByText('New: 3 × 10 at 60 kg')).toBeInTheDocument()
  expect(calls).toEqual(['/sessions/s1/ai-targets/check'])
  await userEvent.click(screen.getByRole('button', { name: 'Use these targets' }))
  expect(await screen.findByText('Targets page')).toBeInTheDocument()
  expect(calls).toHaveLength(2)
})

it('shows a new token once', async () => {
  server.respond = async (request) => {
    if (request.method === 'GET') return Response.json([])
    expect(await request.json()).toEqual({ name: 'Claude', kind: 'connector' })
    return Response.json({ id: 't', kind: 'connector', name: 'Claude', token: 'pbc_secret' })
  }
  open('/', <TokenSettings />)
  await userEvent.click(screen.getByRole('button', { name: 'Create token' }))
  expect(await screen.findByText('pbc_secret')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Done' }))
  expect(screen.queryByText('pbc_secret')).toBeNull()
})
