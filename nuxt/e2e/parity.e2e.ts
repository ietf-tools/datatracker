import { expect, test, type Page } from '@playwright/test'
import { DJANGO_ORIGIN_DEFAULT, HOME_PATH, LOGIN_PATH } from '../app/utils/urls'

// The Nuxt header MUST match the Django header's size, wrapping and control positions, so nothing
// shifts when a user moves between Django and Nuxt pages. Requires Django on DJANGO_ORIGIN.
// Colors are not compared: they may differ where WCAG requires. The footer is not compared.
const django = process.env.DJANGO_ORIGIN ?? DJANGO_ORIGIN_DEFAULT
const widths = [320, 400, 576, 768, 800, 960, 992, 1000, 1008, 1016, 1024, 1032, 1040, 1048, 1100, 1200, 1400]
const POSITION_TOLERANCE_PX = 1

type Box = { x: number; y: number; w: number; h: number }
type Geometry = Record<string, Box | null>

const box = (selector: string) => {
  const el = Array.from(document.querySelectorAll<HTMLElement>(selector)).find((e) => e.getBoundingClientRect().width > 0)
  if (!el) return null
  const r = el.getBoundingClientRect()
  return { x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height }
}

const measureDjango = async (page: Page): Promise<Geometry> => {
  await page.goto(`${django}${HOME_PATH}`, { waitUntil: 'networkidle' })
  await page.evaluate(() => {
    // Dev-only content that production Django does not render.
    document.querySelector<HTMLElement>('.navbar-brand .text-danger')?.remove()
  })
  return page.evaluate(() => {
    const labels = ['Groups', 'Documents', 'Meetings', 'Other', 'User']
    const links = Object.fromEntries(
      Array.from(document.querySelectorAll<HTMLElement>('.navbar-nav > .nav-item > .nav-link')).map((a, i) => {
        const r = a.getBoundingClientRect()
        return [labels[i]!, r.width ? { x: r.left, y: r.top, w: r.width, h: r.height } : null]
      })
    )
    const find = (selector: string) => {
      const el = Array.from(document.querySelectorAll<HTMLElement>(selector)).find((e) => e.getBoundingClientRect().width > 0)
      if (!el) return null
      const r = el.getBoundingClientRect()
      return { x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height }
    }
    return {
      header: find('nav.navbar'),
      brand: find('.navbar-brand'),
      logo: find('.navbar-brand img'),
      ...links,
      reportBug: find('nav .d-xl-inline'),
      signIn: find('nav .btn'),
      search: find('#navbar-doc-search'),
      toggler: find('.navbar-toggler'),
      main: find('main')
    }
  })
}

const measureNuxt = async (page: Page): Promise<Geometry> => {
  await page.goto(HOME_PATH, { waitUntil: 'networkidle' })
  await page.locator('[data-pending]').waitFor({ state: 'detached' })
  return page.evaluate((loginPath) => {
    const find = (selector: string) => {
      const el = Array.from(document.querySelectorAll<HTMLElement>(selector)).find((e) => e.getBoundingClientRect().width > 0)
      if (!el) return null
      const r = el.getBoundingClientRect()
      return { x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height }
    }
    const trigger = (label: string) =>
      Array.from(document.querySelectorAll<HTMLElement>('header nav button')).find((b) => b.textContent?.trim() === label && b.getBoundingClientRect().width > 0)
    const rectOf = (el?: HTMLElement) => {
      if (!el) return null
      const r = el.getBoundingClientRect()
      return { x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height }
    }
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

for (const width of widths) {
  test(`header geometry matches Django at ${width}px`, async ({ browser }) => {
    const context = await browser.newContext({ viewport: { width, height: 900 } })
    const [djangoPage, nuxtPage] = [await context.newPage(), await context.newPage()]
    const expected = await measureDjango(djangoPage)
    const actual = await measureNuxt(nuxtPage)
    await context.close()

    // Same size is the requirement. Compare it exactly.
    expect.soft(actual.header?.h, 'header height').toBeCloseTo(expected.header!.h, 1)
    expect.soft(actual.header?.w, 'header width').toBeCloseTo(expected.header!.w, 1)
    // Django's fixed header overlaps its content when it wraps to two rows, which is not worth copying.
    if (expected.header!.h <= expected.main!.y) {
      expect.soft(actual.main?.y, 'content start').toBeCloseTo(expected.main!.y, 1)
    }

    // Same controls in the same places.
    for (const name of ['brand', 'logo', 'Groups', 'Documents', 'Meetings', 'Other', 'User', 'reportBug', 'signIn', 'search', 'toggler'] as const) {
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
