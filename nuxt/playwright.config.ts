import { defineConfig } from '@playwright/test'

// Requires Django on DJANGO_ORIGIN. PLAYWRIGHT_CHROMIUM_EXECUTABLE overrides the Chromium binary.
export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.e2e.ts',
  use: {
    baseURL: process.env.BASE_URL ?? 'http://localhost:8001',
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined }
  },
  webServer: process.env.BASE_URL ? undefined : { command: 'npm run dev', url: 'http://localhost:8001', reuseExistingServer: true, timeout: 120_000 }
})
