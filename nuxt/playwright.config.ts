import { defineConfig } from '@playwright/test'

// Needs Django on :8000 for the API endpoints. Set PLAYWRIGHT_CHROMIUM_EXECUTABLE to use an
// existing Chromium instead of the one `npx playwright install chromium` provides.
export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.e2e.ts',
  use: {
    baseURL: 'http://localhost:8001',
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined }
  },
  webServer: { command: 'npm run dev', url: 'http://localhost:8001', reuseExistingServer: true, timeout: 120_000 }
})
