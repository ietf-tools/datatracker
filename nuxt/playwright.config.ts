import { defineConfig } from '@playwright/test'

// The tests run without a Datatracker. A mock Django serves the fixtures, and a separate Nuxt dev
// server uses it. PLAYWRIGHT_CHROMIUM_EXECUTABLE overrides the Chromium binary.
const MOCK_DJANGO_PORT = 8101
const NUXT_PORT = 8102

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.e2e.ts',
  projects: [
    { name: 'tests', testIgnore: /site-cache\.e2e\.ts/ },
    // The cache test counts requests to the mock Django. Other tests render pages and would change
    // the counts, so this project MUST run alone, after the others.
    { name: 'cache', testMatch: /site-cache\.e2e\.ts/, dependencies: ['tests'] }
  ],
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
        NUXT_IGNORE_LOCK: '1',
        // A short expiry policy, so the cache tests need seconds and not minutes.
        NUXT_SITE_CACHE_MAX_AGE: '2',
        NUXT_SITE_CACHE_STALE_MAX_AGE: '60'
      },
      url: `http://localhost:${NUXT_PORT}`,
      reuseExistingServer: true,
      timeout: 120_000
    }
  ]
})
