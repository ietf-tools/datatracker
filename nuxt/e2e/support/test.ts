import { expect, test as base } from '@playwright/test'

type AllowBrowserError = (pattern: RegExp) => void

// The `test` of every e2e file. It fails a test that logs a console error or throws an uncaught
// error in the browser, so a failure that the app only logs is not missed. A test that provokes an
// error on purpose, such as a failed request, calls `allowBrowserError` with the message first.
export const test = base.extend<{ allowBrowserError: AllowBrowserError }>({
  allowBrowserError: [
    async ({ context }, use) => {
      const allowedPatterns: RegExp[] = []
      const errors: string[] = []
      context.on('console', (message) => {
        if (message.type() === 'error') {
          errors.push(message.text())
        }
      })
      context.on('weberror', (webError) => errors.push(webError.error().message))
      await use((pattern) => allowedPatterns.push(pattern))
      const unexpected = errors.filter((text) => !allowedPatterns.some((pattern) => pattern.test(text)))
      expect(unexpected, 'unexpected errors in the browser').toEqual([])
    },
    { auto: true }
  ]
})

export { expect }
