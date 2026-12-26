import { createHash } from 'node:crypto'
import { expect, it } from 'vitest'
import { contentSecurityPolicy } from './csp'

it('allows the inline code by hash and only the API as a remote address', () => {
  const policy = contentSecurityPolicy('https://api.example.com/', 'boot()', ':root{}')
  const boot = createHash('sha256').update('boot()').digest('base64')
  expect(policy).toContain(`script-src 'self' 'sha256-${boot}';`)
  expect(policy).toContain("connect-src 'self' https://api.example.com;")
  expect(policy).not.toContain('unsafe')
})
