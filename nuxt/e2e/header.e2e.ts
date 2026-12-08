import type { Page } from '@playwright/test'
import { expect, test } from './support/test'
import { createAxeBuilder } from './support/axe'
import { measureWcag2ContrastRatio } from './support/contrast'
import { normaliseIds } from './support/normalise'
import { DESKTOP_VIEWPORT, REFLOW_SHORT_VIEWPORT } from './support/viewports'
import { HTTP_STATUS } from '../app/utils/http.ts'
import { WCAG22_MIN_FOCUS_OUTLINE_PX, WCAG22_MIN_TARGET_SIZE_PX, WCAG2_NON_TEXT_CONTRAST_RATIO_MIN, WCAG2_REFLOW_VIEWPORT_WIDTH_PX, WCAG2_TEXT_CONTRAST_RATIO_MIN } from '../design/wcag2/thresholds.ts'
import { API_MY_HEADER_PATH, DOC_SEARCH_SUGGESTIONS_PATH, HOME_PATH, STATUS_LATEST_PATH } from '../app/utils/urls'
import { measureBoundingBox } from './support/measureBoundingBox'

const SHORT_DESKTOP_VIEWPORT = { width: DESKTOP_VIEWPORT.width, height: 500 }
const PHONE_SHORT_VIEWPORT = { width: WCAG2_REFLOW_VIEWPORT_WIDTH_PX, height: 256 }
/** The message of the browser for the 404 of a route that does not exist. */
const NOT_FOUND_RESOURCE_PATTERN = /status of 404/
/** The text of Nuxt's warning about markup that differs between the server and the browser. */
const HYDRATION_MESSAGE_PATTERN = /hydrat/i
const SEARCH_VISIBLE_MIN_WIDTH_PX = 768
const WIDTHS_ACROSS_BREAKPOINTS_PX = [WCAG2_REFLOW_VIEWPORT_WIDTH_PX, 576, SEARCH_VISIBLE_MIN_WIDTH_PX, 992, 1200, DESKTOP_VIEWPORT.width]
const TARGET_SIZE_VIEWPORT_HEIGHT_PX = 800
const FOCUS_LABEL_MAX_CHARS = 30
const SCROLLED_PAST_HEADER_PX = 200
const COVERED_BY_HEADER_TOLERANCE_PX = 0.5
const MAX_TAB_PRESSES = 200
const MIN_FOCUS_STOPS_WITH_CRITERIA_OPEN = 20
const MAX_NO_JS_HEADER_HEIGHT_PX = 100
const LONGER_THAN_TOAST_AUTO_DISMISS_MS = 6000
const GROUP_PANE_HEIGHT_TOLERANCE_PX = 1
const MIN_DECLARED_ICON_LINKS = 5
const DEFAULT_MAX_FOCUS_STOPS = 120
const HOME_MAX_FOCUS_STOPS = 200
const MENU_DIALOG_MAX_FOCUS_STOPS = 60
const MIN_FOCUS_STOPS_VISITED = 5
const VERY_SHORT_VIEWPORT_HEIGHT_PX = 300
const GENERATED_SUGGESTION_COUNT = 30

const openPageWhenReady = async (page: Page, path = HOME_PATH) => {
  await page.goto(path)
  await page.waitForLoadState('networkidle')
  // Per-user data has arrived once the user-specific controls are no longer pending.
  await page.locator('[data-pending]').waitFor({ state: 'detached' })
}

for (const colorScheme of ['light', 'dark'] as const) {
  test.describe(`${colorScheme} theme`, () => {
    test.use({ colorScheme })

    test('has no WCAG A/AA violations (menus closed)', async ({ page }) => {
      await openPageWhenReady(page)
      expect((await createAxeBuilder(page).analyze()).violations).toEqual([])
    })

    test('has no WCAG A/AA violations (Groups menu open)', async ({ page }) => {
      await openPageWhenReady(page)
      await page.getByRole('button', { name: 'Groups' }).click()
      await expect(page.getByRole('link', { name: 'Apps & Realtime' })).toBeVisible()
      expect((await createAxeBuilder(page).analyze()).violations).toEqual([])
    })

    test('has no WCAG A/AA violations (User menu open)', async ({ page }) => {
      await openPageWhenReady(page)
      await page.getByRole('button', { name: 'User' }).click()
      await expect(page.getByRole('menuitem').first()).toBeVisible()
      expect((await createAxeBuilder(page).analyze()).violations).toEqual([])
    })
  })
}

test('skip link is the first tab stop, becomes visible, and moves focus to the heading', async ({ page }) => {
  await openPageWhenReady(page)
  await page.keyboard.press('Tab')
  const skip = page.getByRole('link', { name: 'Skip to main content' })
  await expect(skip).toBeFocused()
  await expect(skip).toBeVisible()
  await page.keyboard.press('Enter')
  await expect(page.locator('main h1')).toBeFocused()
  expect(new URL(page.url()).hash).toBe('')
})

test('landmarks: one banner, one labelled main nav, main, contentinfo', async ({ page }) => {
  await openPageWhenReady(page)
  await expect(page.getByRole('banner')).toHaveCount(1)
  await expect(page.getByRole('navigation', { name: 'Main' })).toHaveCount(1)
  await expect(page.getByRole('main')).toHaveCount(1)
  await expect(page.getByRole('contentinfo')).toHaveCount(1)
})

test('the header is fixed and stays visible while the page scrolls, as in Django', async ({ page }) => {
  await openPageWhenReady(page)
  await page.getByText('Additional search criteria').click()
  await page.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' }))
  expect(await page.evaluate(() => scrollY)).toBeGreaterThan(SCROLLED_PAST_HEADER_PX)
  const header = page.getByRole('banner')
  expect(await header.evaluate((el) => getComputedStyle(el).position)).toBe('fixed')
  expect((await measureBoundingBox(header)).y).toBe(0)
})

for (const size of [DESKTOP_VIEWPORT, PHONE_SHORT_VIEWPORT]) {
  test(`the fixed header never covers a focused element (WCAG 2.4.11) at ${size.width}x${size.height}`, async ({ page }) => {
    await page.setViewportSize(size)
    await openPageWhenReady(page)
    await page.getByText('Additional search criteria').click()
    const covered: string[] = []
    const check = async () => {
      const stop = await page.evaluate((labelMax) => {
        const el = document.activeElement
        if (!(el instanceof HTMLElement) || el === document.body || el.tagName.toLowerCase().startsWith('devframes')) return null
        const repeated = el.dataset.coverStop === 'seen'
        el.dataset.coverStop = 'seen'
        const headerElement = document.querySelector('header')
        if (!headerElement) throw new Error('The page has no header element')
        const header = headerElement.getBoundingClientRect()
        const rect = el.getBoundingClientRect()
        return { repeated, inHeader: !!el.closest('header'), top: rect.top, headerBottom: header.bottom, label: `${el.tagName.toLowerCase()} "${(el.getAttribute('aria-label') || el.getAttribute('name') || el.textContent || '').trim().slice(0, labelMax)}"` }
      }, FOCUS_LABEL_MAX_CHARS)
      if (stop && !stop.inHeader && stop.top < stop.headerBottom - COVERED_BY_HEADER_TOLERANCE_PX) {
        covered.push(`${stop.label} top ${stop.top.toFixed(1)}, header bottom ${stop.headerBottom.toFixed(1)}`)
      }
      return stop
    }
    // Forward, which scrolls elements in at the bottom edge. Then backward, which scrolls them in at
    // the top edge, where the header is.
    let stops = 0
    for (let i = 0; i < MAX_TAB_PRESSES; i++) {
      await page.keyboard.press('Tab')
      const stop = await check()
      if (!stop || stop.repeated) break
      stops++
    }
    for (let i = 0; i < stops; i++) {
      await page.keyboard.press('Shift+Tab')
      await check()
    }
    expect(stops).toBeGreaterThan(MIN_FOCUS_STOPS_WITH_CRITERIA_OPEN)
    expect(covered).toEqual([])
  })
}

test('without JavaScript the menu iframe is below the header and does not cover the page', async ({ browser }) => {
  const page = await (await browser.newContext({ javaScriptEnabled: false })).newPage()
  await page.goto(HOME_PATH)
  const header = await measureBoundingBox(page.getByRole('banner'))
  const iframe = await measureBoundingBox(page.locator('iframe[title="Site menu"]'))
  expect(header.height).toBeLessThan(MAX_NO_JS_HEADER_HEIGHT_PX)
  expect(iframe.y).toBeGreaterThanOrEqual(header.y + header.height)
})

test('main nav is a disclosure: Enter opens, Tab reaches links, Escape closes and returns focus', async ({ page }) => {
  await openPageWhenReady(page)
  const groups = page.getByRole('button', { name: 'Groups' })
  await groups.focus()
  await page.keyboard.press('Enter')
  await expect(groups).toHaveAttribute('aria-expanded', 'true')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Apps & Realtime' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(groups).toHaveAttribute('aria-expanded', 'false')
  await expect(groups).toBeFocused()
})

test('Groups menu previews groups for the focused parent and arrows move between the panes', async ({ page }) => {
  await openPageWhenReady(page)
  await page.getByRole('button', { name: 'Groups' }).click()
  const parent = page.getByRole('link', { name: 'Apps & Realtime' })
  await parent.focus()
  const pane = page.getByTestId('group-pane')
  await expect(pane.getByRole('link').first()).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await expect(pane.getByRole('link').first()).toBeFocused()
  await page.keyboard.press('ArrowLeft')
  await expect(parent).toBeFocused()
})

test('user menu is an ARIA menu opened from a button and closed with Escape', async ({ page }) => {
  await openPageWhenReady(page)
  const user = page.getByRole('button', { name: 'User' })
  await user.click()
  await expect(page.getByRole('menu')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('menu')).toHaveCount(0)
  await expect(user).toBeFocused()
})

test('Left and Right arrows move between the top-level items, including the User menu', async ({ page }) => {
  await openPageWhenReady(page)
  const triggers = page.locator('header nav[aria-label="Main"]').getByRole('button')
  const last = await triggers.count()
  await triggers.first().focus()
  for (let i = 1; i < last; i++) await page.keyboard.press('ArrowRight')
  await expect(page.getByRole('button', { name: 'User' })).toBeFocused()
  await page.keyboard.press('ArrowLeft')
  await expect(triggers.nth(last - 2)).toBeFocused()
})

test('document search is a combobox that announces suggestions', async ({ page }) => {
  await openPageWhenReady(page)
  const search = page.getByRole('combobox', { name: 'Document search' })
  await search.fill('rfc9000')
  await expect(search).toHaveAttribute('aria-expanded', 'true')
  await expect(page.getByRole('option', { name: 'RFC9000' })).toBeVisible()
})

test.describe('small screens', () => {
  test.use({ viewport: REFLOW_SHORT_VIEWPORT })

  test('reflows at 320px with no horizontal scrolling (WCAG 1.4.10)', async ({ page }) => {
    await openPageWhenReady(page)
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(overflow).toBeLessThanOrEqual(0)
  })

  test('menu dialog opens, is labelled, and Escape returns focus to the Menu button', async ({ page }) => {
    await openPageWhenReady(page)
    const menu = page.getByRole('button', { name: 'Menu' })
    await menu.click()
    await expect(page.getByRole('dialog', { name: 'Menu' })).toBeVisible()
    await page.getByRole('dialog').getByRole('button', { name: 'Documents' }).click()
    await expect(page.getByRole('dialog').getByRole('link', { name: 'Search' })).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(menu).toBeFocused()
  })

  test('document search is hidden below 768px, as in Django, and shown from 768px', async ({ page }) => {
    await openPageWhenReady(page)
    const search = page.getByRole('combobox', { name: 'Document search' })
    await expect(search).toBeHidden()
    await page.setViewportSize({ width: SEARCH_VISIBLE_MIN_WIDTH_PX, height: REFLOW_SHORT_VIEWPORT.height })
    await expect(search).toBeVisible()
  })
})

test('the server render is identical with and without a session cookie', async ({ request }) => {
  const anonymous = await (await request.get(HOME_PATH)).text()
  const withCookie = await (await request.get(HOME_PATH, { headers: { cookie: 'sessionid=not-a-real-session; csrftoken=x' } })).text()
  // Ignore the per-request id the dev server embeds for its error overlay.
  expect(normaliseIds(withCookie)).toBe(normaliseIds(anonymous))
})

test('renders without hydration warnings', async ({ page }) => {
  const problems: string[] = []
  page.on('console', (message) => {
    if (message.type() !== 'warning' && message.type() !== 'error') {
      return
    }
    problems.push(message.text())
  })
  await openPageWhenReady(page)
  expect(problems.filter((text) => HYDRATION_MESSAGE_PATTERN.test(text))).toEqual([])
})

test('survives the WCAG 1.4.12 text spacing overrides without clipping or overflow', async ({ page }) => {
  await openPageWhenReady(page)
  await page.addStyleTag({
    content: '* { line-height: 1.5 !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; } p { margin-bottom: 2em !important; }'
  })
  const clipped = await page.evaluate(() =>
    Array.from(document.querySelectorAll('header *, footer *:not(.sr-only)'))
      .filter((el) => !el.classList.contains('sr-only'))
      .filter((el) => {
        const style = getComputedStyle(el)
        return style.overflow !== 'visible' && (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1)
      })
      .map((el) => el.tagName.toLowerCase())
  )
  expect(clipped).toEqual([])
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(overflow).toBeLessThanOrEqual(0)
})

test.describe('site status notice', () => {
  const notice = { hasMessage: true, id: 7, title: 'Maintenance tonight', body: 'Brief downtime.', url: '/status/maintenance', date: '2026-12-02' }

  test('shows an active notice, does not time out, and stays dismissed', async ({ page }) => {
    await page.route(`**${STATUS_LATEST_PATH}`, (route) => route.fulfill({ json: notice }))
    await openPageWhenReady(page)
    const toast = page.getByTestId('status-7')
    await expect(toast).toBeVisible()
    await expect(toast.getByRole('link', { name: /Read more/ })).toHaveAttribute('href', '/status/maintenance')
    await page.waitForTimeout(LONGER_THAN_TOAST_AUTO_DISMISS_MS) // Reka's default auto-dismiss is 5s
    await expect(toast).toBeVisible()
    expect((await createAxeBuilder(page).analyze()).violations).toEqual([])
    await toast.getByRole('button', { name: 'Dismiss' }).click()
    await expect(toast).toHaveCount(0)
    await page.reload()
    await page.waitForLoadState('networkidle')
    await expect(page.getByTestId('status-7')).toHaveCount(0)
  })

  test('shows nothing when there is no notice', async ({ page }) => {
    await page.route(`**${STATUS_LATEST_PATH}`, (route) => route.fulfill({ json: { hasMessage: false } }))
    await openPageWhenReady(page)
    await expect(page.getByTestId('status-7')).toHaveCount(0)
  })
})

test('no API contract warnings are logged in the browser', async ({ page }) => {
  const contract: string[] = []
  page.on('console', (message) => {
    if (!message.text().includes('[api contract]')) {
      return
    }
    contract.push(message.text())
  })
  await openPageWhenReady(page)
  await page.getByRole('button', { name: 'Groups' }).click()
  await expect(page.getByRole('link', { name: 'Apps & Realtime' })).toBeVisible()
  await page.getByRole('link', { name: 'Apps & Realtime' }).focus() // triggers the group lists fetch
  await expect(page.getByTestId('group-pane').getByRole('link').first()).toBeVisible()
  expect(contract).toEqual([])
})

test.describe('signed in as an Area Director (fixture)', () => {
  test.beforeEach(async ({ page }) => {
    await page.route(`**${API_MY_HEADER_PATH}`, (route) => route.fulfill({ path: 'fixtures/my-header.ad.json' }))
  })

  test('shows the username, no Sign in button, role items, and a Sign out form with the CSRF token', async ({ page }) => {
    await openPageWhenReady(page)
    await expect(page.getByRole('link', { name: 'Sign in' })).toHaveCount(0)
    const user = page.getByRole('button', { name: 'area.director' })
    await user.click()
    await expect(page.getByRole('menuitem', { name: 'Sign out' })).toBeVisible()
    await expect(page.getByRole('menuitem', { name: 'AD dashboard' })).toBeVisible()
    await expect(page.locator('form[action="/accounts/logout/"] input[name=csrfmiddlewaretoken]')).toHaveValue('fixture-csrf-token')
    expect((await createAxeBuilder(page).analyze()).violations).toEqual([])
  })

  test('appends per-user items to the Documents menu', async ({ page }) => {
    await openPageWhenReady(page)
    await page.getByRole('button', { name: 'Documents' }).click()
    await expect(page.getByRole('link', { name: 'My tracked docs' })).toBeVisible()
  })
})

test.describe('Groups menu sizing', () => {
  const measureTestIdBox = (page: Page, testId: string) => measureBoundingBox(page.getByTestId(testId))

  test('the group pane is the same height as the parent list for every parent', async ({ page }) => {
    await openPageWhenReady(page)
    await page.getByRole('button', { name: 'Groups' }).click()
    const parents = ['Apps & Realtime', 'Internet', 'Security', 'IAB']
    for (const name of parents) {
      await page.getByRole('link', { name, exact: true }).first().hover()
      await expect(page.getByTestId('group-pane')).toBeVisible()
      const list = await measureBoundingBox(page.locator('[data-reka-navigation-menu] div.min-w-52'))
      expect(Math.abs((await measureTestIdBox(page, 'group-pane')).height - list.height), name).toBeLessThanOrEqual(GROUP_PANE_HEIGHT_TOLERANCE_PX)
    }
  })

  test('on a short viewport every link in the panel can be reached by scrolling the panel', async ({ page }) => {
    await page.setViewportSize(SHORT_DESKTOP_VIEWPORT)
    await openPageWhenReady(page)
    await page.getByRole('button', { name: 'Groups' }).click()
    await page.getByRole('link', { name: 'Security', exact: true }).first().hover()
    await expect(page.getByTestId('group-pane')).toBeVisible()
    const last = page.getByRole('link', { name: 'Non-WG lists' })
    await last.scrollIntoViewIfNeeded()
    await expect(last).toBeInViewport()
  })
})

test('header controls meet the WCAG 2.5.8 minimum target size (24 x 24 CSS px) at every width', async ({ page }) => {
  for (const width of WIDTHS_ACROSS_BREAKPOINTS_PX) {
    await page.setViewportSize({ width, height: TARGET_SIZE_VIEWPORT_HEIGHT_PX })
    await openPageWhenReady(page)
    const small = await page.evaluate(([minSize, labelMax]) =>
      Array.from(document.querySelectorAll('header a[href], header button, header input'))
        .map((el) => ({ el, r: el.getBoundingClientRect() }))
        .filter(({ r }) => r.width > 0 && (r.width < minSize || r.height < minSize))
        .map(({ el, r }) => `${el.tagName.toLowerCase()} "${(el.textContent || el.getAttribute('aria-label') || '').trim().slice(0, labelMax)}" ${r.width.toFixed(1)}x${r.height.toFixed(1)}`),
    [WCAG22_MIN_TARGET_SIZE_PX, FOCUS_LABEL_MAX_CHARS] as const)
    expect(small, `${width}px`).toEqual([])
  }
})

test('buttons, dropdown controls and menu items show a pointer cursor, as in Django', async ({ page }) => {
  await openPageWhenReady(page)
  const cursor = (locator: ReturnType<Page['locator']>) => locator.evaluate((el) => getComputedStyle(el).cursor)
  expect(await cursor(page.getByRole('button', { name: 'Documents' }))).toBe('pointer')
  await page.getByRole('button', { name: 'User' }).click()
  expect(await cursor(page.getByRole('menuitem').first())).toBe('pointer')
  await page.keyboard.press('Escape')
  await page.getByRole('combobox', { name: 'Document search' }).fill('rfc9000')
  expect(await cursor(page.getByRole('option', { name: 'RFC9000' }))).toBe('pointer')
})

test('declares icons that load', async ({ page, request }) => {
  await openPageWhenReady(page)
  const hrefs = await page.locator('link[rel~="icon"], link[rel="apple-touch-icon"], link[rel="mask-icon"], link[rel="manifest"]').evaluateAll((links) => links.flatMap((link) => (link instanceof HTMLLinkElement ? [link.href] : [])))
  expect(hrefs.length).toBeGreaterThanOrEqual(MIN_DECLARED_ICON_LINKS)
  for (const href of hrefs) {
    expect((await request.get(href)).status(), href).toBe(HTTP_STATUS.ok)
  }
})

for (const colorScheme of ['light', 'dark'] as const) {
  test(`placeholder text meets 4.5:1 contrast (${colorScheme}); axe does not check it`, async ({ browser }) => {
    const page = await (await browser.newContext({ colorScheme })).newPage()
    await openPageWhenReady(page)
    const colors = await page.evaluate(() =>
      Array.from(document.querySelectorAll('input[placeholder]'))
        .filter((input) => input.getBoundingClientRect().width > 0)
        .map((input) => ({ fg: getComputedStyle(input, '::placeholder').color, bg: getComputedStyle(input).backgroundColor }))
    )
    expect(colors.length).toBeGreaterThan(0)
    for (const { fg, bg } of colors) expect(await measureWcag2ContrastRatio(page, fg, bg)).toBeGreaterThanOrEqual(WCAG2_TEXT_CONTRAST_RATIO_MIN)
  })
}

for (const colorScheme of ['light', 'dark'] as const) {
  test.describe(`highlighted items have a visible focus indicator (${colorScheme})`, () => {
    test.use({ colorScheme })

    /** The outline MUST be wide enough and contrast enough against the item's own background. */
    const expectVisibleIndicator = async (page: Page, item: ReturnType<Page['locator']>) => {
      const style = await item.evaluate((el) => {
        const s = getComputedStyle(el)
        const parentBackground = getComputedStyle(el.closest('[role=listbox],[role=menu]') ?? document.body).backgroundColor
        return { width: parseFloat(s.outlineWidth), style: s.outlineStyle, color: s.outlineColor, background: parentBackground }
      })
      expect(style.style).not.toBe('none')
      expect(style.width).toBeGreaterThanOrEqual(WCAG22_MIN_FOCUS_OUTLINE_PX)
      expect(await measureWcag2ContrastRatio(page, style.color, style.background)).toBeGreaterThanOrEqual(WCAG2_NON_TEXT_CONTRAST_RATIO_MIN)
    }

    test('search suggestions', async ({ page }) => {
      await page.route(`**${DOC_SEARCH_SUGGESTIONS_PATH}**`, (route) => route.fulfill({ json: [{ id: 1, url: '/doc/a/', text: 'draft-a' }, { id: 2, url: '/doc/b/', text: 'draft-b' }] }))
      await openPageWhenReady(page)
      await page.getByRole('combobox', { name: 'Document search' }).fill('draft')
      await expect(page.getByRole('listbox').getByRole('option')).toHaveCount(2)
      await page.keyboard.press('ArrowDown')
      await expectVisibleIndicator(page, page.getByRole('listbox').locator('[data-highlighted]'))
    })

    test('User menu items', async ({ page }) => {
      await openPageWhenReady(page)
      await page.getByRole('button', { name: 'User' }).focus()
      await page.keyboard.press('ArrowDown')
      await expectVisibleIndicator(page, page.getByRole('menu').locator('[data-highlighted]').first())
    })
  })
}

/** Tabs through the page and returns a description of every focus stop that has no visible indicator. */
const stopsWithoutIndicator = async (page: Page, maxStops = DEFAULT_MAX_FOCUS_STOPS): Promise<string[]> => {
  const failures: string[] = []
  let stops = 0
  for (let i = 0; i < maxStops; i++) {
    await page.keyboard.press('Tab')
    const stop = await page.evaluate((labelMax) => {
      const el = document.activeElement
      if (!(el instanceof HTMLElement) || el === document.body) return null
      // The Nuxt DevTools overlay is not part of the site.
      if (el.tagName.toLowerCase().startsWith('devframes')) return { skip: true as const }
      // Focus has wrapped around once it reaches an element that was already a stop.
      const repeated = el.dataset.focusStop === 'seen'
      el.dataset.focusStop = 'seen'
      const style = getComputedStyle(el)
      // An outline drawn outside the element (offset >= 0) is drawn over the background behind it.
      // One drawn inside (negative offset) is drawn over the element's own background.
      const outside = parseFloat(style.outlineOffset) >= 0
      const start = outside ? el.parentElement : el
      let backdrop = 'rgb(255, 255, 255)'
      for (let node: HTMLElement | null = start; node; node = node.parentElement) {
        const color = getComputedStyle(node).backgroundColor
        if (color.endsWith(', 0)') || color === 'transparent') {
          continue
        }
        backdrop = color
        break
      }
      const name = el.getAttribute('aria-label') || el.getAttribute('name') || el.textContent || ''
      const label = `${el.tagName.toLowerCase()} "${name.trim().slice(0, labelMax)}"`
      return { skip: false as const, repeated, label, outlineStyle: style.outlineStyle, outlineWidth: parseFloat(style.outlineWidth), outlineColor: style.outlineColor, boxShadow: style.boxShadow, backdrop }
    }, FOCUS_LABEL_MAX_CHARS)
    if (!stop || stop.repeated) break
    if (stop.skip) continue
    stops++
    const hasShadow = stop.boxShadow !== 'none'
    const hasOutline = stop.outlineStyle !== 'none' && stop.outlineWidth >= WCAG22_MIN_FOCUS_OUTLINE_PX
    if (!hasShadow && !hasOutline) {
      failures.push(`${stop.label}: no focus indicator`)
    } else if (!hasShadow && (await measureWcag2ContrastRatio(page, stop.outlineColor, stop.backdrop)) < WCAG2_NON_TEXT_CONTRAST_RATIO_MIN) {
      failures.push(`${stop.label}: focus indicator below 3:1`)
    }
  }
  expect(stops, 'focus stops visited').toBeGreaterThan(MIN_FOCUS_STOPS_VISITED)
  return failures
}

for (const colorScheme of ['light', 'dark'] as const) {
  test.describe(`every keyboard focus stop shows a focus indicator (${colorScheme})`, () => {
    test.use({ colorScheme })

    test('home page with the criteria open', async ({ page }) => {
      await openPageWhenReady(page)
      await page.getByText('Additional search criteria').click()
      expect(await stopsWithoutIndicator(page, HOME_MAX_FOCUS_STOPS)).toEqual([])
    })

    test('small-screen menu dialog', async ({ page }) => {
      await page.setViewportSize(REFLOW_SHORT_VIEWPORT)
      await openPageWhenReady(page)
      await page.getByRole('button', { name: 'Menu' }).click()
      await page.getByRole('dialog').getByRole('button', { name: 'Documents' }).click()
      expect(await stopsWithoutIndicator(page, MENU_DIALOG_MAX_FOCUS_STOPS)).toEqual([])
    })
  })
}

test.describe('menu panels stay inside a short viewport and scroll within it (Django does not cap them)', () => {
  const height = VERY_SHORT_VIEWPORT_HEIGHT_PX
  test.use({ viewport: { width: DESKTOP_VIEWPORT.width, height } })
  const bottomOf = async (locator: ReturnType<Page['locator']>) => {
    const box = await measureBoundingBox(locator)
    return box.y + box.height
  }

  test('Groups and Documents panels', async ({ page }) => {
    await openPageWhenReady(page)
    for (const name of ['Groups', 'Documents']) {
      await page.getByRole('button', { name, exact: true }).click()
      const panel = page.locator('[data-reka-navigation-menu] .absolute.top-full').first()
      await expect(panel).toBeVisible()
      expect(await bottomOf(panel), name).toBeLessThanOrEqual(height)
      await page.keyboard.press('Escape')
    }
  })

  test('User menu', async ({ page }) => {
    await openPageWhenReady(page)
    await page.getByRole('button', { name: 'User' }).click()
    expect(await bottomOf(page.getByRole('menu'))).toBeLessThanOrEqual(height)
  })

  test('search suggestions', async ({ page }) => {
    await page.route(`**${DOC_SEARCH_SUGGESTIONS_PATH}**`, (route) => route.fulfill({ json: Array.from({ length: GENERATED_SUGGESTION_COUNT }, (_, i) => ({ id: i, url: `/doc/${i}/`, text: `draft-example-${i}` })) }))
    await openPageWhenReady(page)
    await page.getByRole('combobox', { name: 'Document search' }).fill('example')
    await expect(page.getByRole('listbox')).toBeVisible()
    expect(await bottomOf(page.getByRole('listbox'))).toBeLessThanOrEqual(height)
  })
})

test('an unknown route shows the site error page with the header, not the Nuxt default', async ({ page, allowBrowserError }) => {
  allowBrowserError(NOT_FOUND_RESOURCE_PATTERN)
  const response = await page.goto('/no-such-page/')
  expect(response?.status()).toBe(HTTP_STATUS.notFound)
  await expect(page.getByRole('heading', { level: 1, name: 'Page not found' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Go to the home page' })).toHaveAttribute('href', HOME_PATH)
  await expect(page.locator('header').first()).toBeVisible()
  expect((await createAxeBuilder(page).analyze()).violations).toEqual([])
})
