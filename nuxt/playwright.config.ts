import { defineConfig } from '@playwright/test'
import { MOCK_DJANGO_PORT, NUXT_PORT } from './e2e/support/ports.ts'

// The tests run without a Datatracker. A mock Django serves the fixtures, and a separate Nuxt dev
// server uses it. PLAYWRIGHT_CHROMIUM_EXECUTABLE overrides the Chromium binary.
const WEB_SERVER_TIMEOUT_MS = 120_000

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.e2e.ts',
  use: {
    baseURL: `http://localhost:${NUXT_PORT}`,
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined }
  },
  webServer: [
    {
      command: 'node e2e/support/mock-django.ts',
      env: { MOCK_DJANGO_PORT: String(MOCK_DJANGO_PORT) },
      url: `http://localhost:${MOCK_DJANGO_PORT}/api/anon/v1/_site.json`,
      reuseExistingServer: true
    },
    {
      command: `npx nuxt dev --port ${NUXT_PORT}`,
      env: {
        DJANGO_ORIGIN: `http://localhost:${MOCK_DJANGO_PORT}`,
        NUXT_IGNORE_LOCK: '1'
      },
      url: `http://localhost:${NUXT_PORT}`,
      reuseExistingServer: true,
      timeout: WEB_SERVER_TIMEOUT_MS
    }
  ]
})
