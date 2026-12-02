// Records the Django header geometry that parity.e2e.ts compares against. Run it when the Django
// header changes. It needs a running Datatracker (DJANGO_ORIGIN, default in utils/urls.ts) and
// PLAYWRIGHT_CHROMIUM_EXECUTABLE if Playwright's own Chromium is not installed.
import { writeFileSync } from 'node:fs'
import { chromium } from '@playwright/test'
import { DJANGO_ORIGIN_DEFAULT } from '../../app/utils/urls.ts'
import { measureDjango, WIDTHS, type Geometry } from './header-geometry.ts'

const origin = process.env.DJANGO_ORIGIN ?? DJANGO_ORIGIN_DEFAULT
const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined })
const recorded: Record<number, Geometry> = {}
for (const width of WIDTHS) {
  const page = await browser.newPage({ viewport: { width, height: 900 } })
  recorded[width] = await measureDjango(page, origin)
  await page.close()
}
await browser.close()
writeFileSync(new URL('../../fixtures/django-header.json', import.meta.url), JSON.stringify(recorded, null, 2) + '\n')
console.log(`Recorded ${WIDTHS.length} widths from ${origin}`)
