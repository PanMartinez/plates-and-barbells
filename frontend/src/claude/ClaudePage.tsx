import { useState } from 'react'
import { TextField, Toggle } from '../ui/fields'
import { BackLink, BottomNav, Button, PageTitle, SectionHeader } from '../ui/kit'
import { API_URL } from '../api/client'
import {
  DEFAULT_PROMPT,
  PLACEHOLDERS,
  getConnected,
  getPrompt,
  setConnected,
  setPrompt,
} from './prompt'
import TokenSettings from './TokenSettings'

export default function ClaudePage() {
  const [connected, setOn] = useState(getConnected)
  const [prompt, setText] = useState(getPrompt)

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-3 px-5 pt-5">
      <BackLink to="/settings">Settings</BackLink>
      <PageTitle>Claude</PageTitle>

      <section className="flex flex-col gap-3">
        <h2>
          <SectionHeader label="Connector" />
        </h2>
        <p>
          With the connector, Claude reads your log and suggests targets by itself. Without it, you
          copy the workout to Claude and paste its answer back.
        </p>
        <p>1. Create a connector token below.</p>
        <p>2. In Claude, add a custom connector with this address:</p>
        <p className="border-2 border-fg p-3 break-all normal-case select-all">{API_URL}/mcp</p>
        <p>
          3. For sign-in choose API key, paste the token, and send it as Authorization: Bearer. If
          there is no such choice, add a request header named authorization with the value Bearer, a
          space and the token.
        </p>
        <p>Claude can only reach an address that is open to the internet over HTTPS.</p>
        <Toggle
          value={connected}
          onChange={(value) => {
            setConnected(value)
            setOn(value)
          }}
        >
          {connected ? 'Connector is set up' : 'I have set up the connector'}
        </Toggle>
      </section>

      <TokenSettings />

      <section className="flex flex-col gap-3">
        <h2>
          <SectionHeader label="Analysis prompt" />
        </h2>
        <p>
          What Claude is asked about a workout. The app fills in{' '}
          <span className="normal-case">{PLACEHOLDERS.join(' and ')}</span>, and adds how to answer.
          Saved on this device.
        </p>
        <TextField
          label="Prompt"
          multiline
          rows={10}
          value={prompt}
          onChange={(text) => {
            setText(text)
            setPrompt(text)
          }}
        />
        <Button
          disabled={prompt === DEFAULT_PROMPT}
          onClick={() => {
            setText(DEFAULT_PROMPT)
            setPrompt(DEFAULT_PROMPT)
          }}
        >
          Reset the prompt
        </Button>
      </section>
      <div className="flex-1" />
      <BottomNav />
    </main>
  )
}
