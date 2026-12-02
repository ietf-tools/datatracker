import { expect, test, type Page } from '@playwright/test'
import { HOME_PATH, LOGIN_PATH } from '../app/utils/urls'
import baseline from '../fixtures/django-header.json' with { type: 'json' }
import { WIDTHS, type Geometry } from './support/header-geometry'

// The Nuxt header MUST match the Django header's size, wrapping and control positions, so nothing
// shifts when a user moves between Django and Nuxt pages. The Django header is the recorded
// baseline in fixtures/django-header.json, which `npm run parity:record` regenerates from a running
// Datatracker. Colors and the footer are not compared.
const POSITION_TOLERANCE_PX = 1

const measureNuxt = async (page: Page): Promise<Geometry> => {
  await page.goto(HOME_PATH, { waitUntil: 'networkidle' })
  await page.locator('[data-pending]').waitFor({ state: 'detached' })
  return page.evaluate((loginPath) => {
    const rectOf = (el?: Element | null) => {
      if (!el) return null
      const r = el.getBoundingClientRect()
      return r.width ? { x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height } : null
    }
    const find = (selector: string) => rectOf(Array.from(document.querySelectorAll(selector)).find((e) => e.getBoundingClientRect().width > 0))
    const trigger = (label: string) =>
      Array.from(document.querySelectorAll('header nav button')).find((b) => b.textContent?.trim() === label && b.getBoundingClientRect().width > 0)
    return {
      header: find('header'),
      brand: find('header a[href="/"]'),
      logo: find('header a[href="/"] img'),
      Groups: rectOf(trigger('Groups')),
      Documents: rectOf(trigger('Documents')),
      Meetings: rectOf(trigger('Meetings')),
      Other: rectOf(trigger('Other')),
      User: rectOf(trigger('User')),
      reportBug: find('header a[target="_blank"]'),
      signIn: find(`header a[href^="${loginPath}"]`),
      search: find('header input[role="combobox"]'),
      toggler: find('header button[aria-label="Menu"]'),
      main: find('main')
    }
  }, LOGIN_PATH)
}

for (const width of WIDTHS) {
  test(`header geometry matches Django at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    const expected = (baseline as unknown as Record<number, Geometry>)[width]!
    const actual = await measureNuxt(page)

    // Same size is the requirement. Compare it exactly.
    expect.soft(actual.header?.h, 'header height').toBeCloseTo(expected.header!.h, 1)
    expect.soft(actual.header?.w, 'header width').toBeCloseTo(expected.header!.w, 1)
    // Django's fixed header overlaps its content when it wraps to two rows, which is not worth copying.
    if (expected.header!.h <= expected.main!.y) {
      expect.soft(actual.main?.y, 'content start').toBeCloseTo(expected.main!.y, 1)
    }

    // Same controls in the same places.
    for (const name of ['brand', 'logo', 'Groups', 'Documents', 'Meetings', 'Other', 'User', 'reportBug', 'signIn', 'search', 'toggler']) {
      const want = expected[name]
      const got = actual[name]
      expect.soft(Boolean(got), `${name} presence`).toBe(Boolean(want))
      if (want && got) {
        for (const key of ['x', 'y', 'w', 'h'] as const) {
          expect.soft(Math.abs(got[key] - want[key]), `${name}.${key} (nuxt ${got[key].toFixed(1)}, django ${want[key].toFixed(1)})`).toBeLessThanOrEqual(POSITION_TOLERANCE_PX)
        }
      }
    }
  })
}
