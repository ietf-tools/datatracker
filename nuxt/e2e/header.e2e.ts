import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { contrastRatio } from './support/contrast'
import { API_MY_HEADER_PATH, DOC_SEARCH_PATH, DOC_SEARCH_SUGGESTIONS_PATH, HOME_PATH, STATUS_LATEST_PATH } from '../app/utils/urls'

// The Nuxt DevTools overlay is not part of the site and fails some axe rules.
const axe = (page: Page) => new AxeBuilder({ page }).exclude('devframes-onboard').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])

const ready = async (page: Page, path = HOME_PATH) => {
  await page.goto(path)
  await page.waitForLoadState('networkidle')
  // Per-user data has arrived once the user-specific controls are no longer pending.
  await page.locator('[data-pending]').waitFor({ state: 'detached' })
}

for (const colorScheme of ['light', 'dark'] as const) {
  test.describe(`${colorScheme} theme`, () => {
    test.use({ colorScheme })

    test('has no WCAG A/AA violations (menus closed)', async ({ page }) => {
      await ready(page)
      expect((await axe(page).analyze()).violations).toEqual([])
    })

    test('has no WCAG A/AA violations (Groups menu open)', async ({ page }) => {
      await ready(page)
      await page.getByRole('button', { name: 'Groups' }).click()
      await expect(page.getByRole('link', { name: 'Apps & Realtime' })).toBeVisible()
      expect((await axe(page).analyze()).violations).toEqual([])
    })

    test('has no WCAG A/AA violations (User menu open)', async ({ page }) => {
      await ready(page)
      await page.getByRole('button', { name: 'User' }).click()
      await expect(page.getByRole('menuitem').first()).toBeVisible()
      expect((await axe(page).analyze()).violations).toEqual([])
    })
  })
}

test('skip link is the first tab stop, becomes visible, and moves focus to the heading', async ({ page }) => {
  await ready(page)
  await page.keyboard.press('Tab')
  const skip = page.getByRole('link', { name: 'Skip to main content' })
  await expect(skip).toBeFocused()
  await expect(skip).toBeVisible()
  await page.keyboard.press('Enter')
  await expect(page.locator('main h1')).toBeFocused()
  expect(new URL(page.url()).hash).toBe('')
})

test('landmarks: one banner, one labelled main nav, main, contentinfo', async ({ page }) => {
  await ready(page)
  await expect(page.getByRole('banner')).toHaveCount(1)
  await expect(page.getByRole('navigation', { name: 'Main' })).toHaveCount(1)
  await expect(page.getByRole('main')).toHaveCount(1)
  await expect(page.getByRole('contentinfo')).toHaveCount(1)
})

test('the header is fixed and stays visible while the page scrolls, as in Django', async ({ page }) => {
  await ready(page)
  await page.getByText('Additional search criteria').click()
  await page.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' }))
  expect(await page.evaluate(() => scrollY)).toBeGreaterThan(200)
  const header = page.getByRole('banner')
  expect(await header.evaluate((el) => getComputedStyle(el).position)).toBe('fixed')
  expect((await header.boundingBox())!.y).toBe(0)
})

for (const size of [{ width: 1400, height: 900 }, { width: 320, height: 256 }]) {
  test(`the fixed header never covers a focused element (WCAG 2.4.11) at ${size.width}x${size.height}`, async ({ page }) => {
    await page.setViewportSize(size)
    await ready(page)
    await page.getByText('Additional search criteria').click()
    const covered: string[] = []
    const check = async () => {
      const stop = await page.evaluate(() => {
        const el = document.activeElement as HTMLElement | null
        if (!el || el === document.body || el.tagName.toLowerCase().startsWith('devframes')) return null
        const repeated = el.dataset.coverStop === 'seen'
        el.dataset.coverStop = 'seen'
        const header = document.querySelector('header')!.getBoundingClientRect()
        const rect = el.getBoundingClientRect()
        return { repeated, inHeader: !!el.closest('header'), top: rect.top, headerBottom: header.bottom, label: `${el.tagName.toLowerCase()} "${(el.getAttribute('aria-label') || el.getAttribute('name') || el.textContent || '').trim().slice(0, 25)}"` }
      })
      if (stop && !stop.inHeader && stop.top < stop.headerBottom - 0.5) {
        covered.push(`${stop.label} top ${stop.top.toFixed(1)}, header bottom ${stop.headerBottom.toFixed(1)}`)
      }
      return stop
    }
    // Forward, which scrolls elements in at the bottom edge. Then backward, which scrolls them in at
    // the top edge, where the header is.
    let stops = 0
    for (let i = 0; i < 200; i++) {
      await page.keyboard.press('Tab')
      const stop = await check()
      if (!stop || stop.repeated) break
      stops++
    }
    for (let i = 0; i < stops; i++) {
      await page.keyboard.press('Shift+Tab')
      await check()
    }
    expect(stops).toBeGreaterThan(20)
    expect(covered).toEqual([])
  })
}

test('without JavaScript the menu iframe is below the header and does not cover the page', async ({ browser }) => {
  const page = await (await browser.newContext({ javaScriptEnabled: false })).newPage()
  await page.goto(HOME_PATH)
  const header = (await page.getByRole('banner').boundingBox())!
  const iframe = (await page.locator('iframe[title="Site menu"]').boundingBox())!
  expect(header.height).toBeLessThan(100)
  expect(iframe.y).toBeGreaterThanOrEqual(header.y + header.height)
})

test('main nav is a disclosure: Enter opens, Tab reaches links, Escape closes and returns focus', async ({ page }) => {
  await ready(page)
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
  await ready(page)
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
  await ready(page)
  const user = page.getByRole('button', { name: 'User' })
  await user.click()
  await expect(page.getByRole('menu')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('menu')).toHaveCount(0)
  await expect(user).toBeFocused()
})

test('Left and Right arrows move between the top-level items, including the User menu', async ({ page }) => {
  await ready(page)
  const triggers = page.locator('header nav[aria-label="Main"]').getByRole('button')
  const last = await triggers.count()
  await triggers.first().focus()
  for (let i = 1; i < last; i++) await page.keyboard.press('ArrowRight')
  await expect(page.getByRole('button', { name: 'User' })).toBeFocused()
  await page.keyboard.press('ArrowLeft')
  await expect(triggers.nth(last - 2)).toBeFocused()
})

test('document search is a combobox that announces suggestions', async ({ page }) => {
  await ready(page)
  const search = page.getByRole('combobox', { name: 'Document search' })
  await search.fill('rfc9000')
  await expect(search).toHaveAttribute('aria-expanded', 'true')
  await expect(page.getByRole('option', { name: 'RFC9000' })).toBeVisible()
})

test.describe('small screens', () => {
  test.use({ viewport: { width: 320, height: 640 } })

  test('reflows at 320px with no horizontal scrolling (WCAG 1.4.10)', async ({ page }) => {
    await ready(page)
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(overflow).toBeLessThanOrEqual(0)
  })

  test('menu dialog opens, is labelled, and Escape returns focus to the Menu button', async ({ page }) => {
    await ready(page)
    const menu = page.getByRole('button', { name: 'Menu' })
    await menu.click()
    await expect(page.getByRole('dialog', { name: 'Menu' })).toBeVisible()
    await page.getByRole('dialog').getByRole('button', { name: 'Documents' }).click()
    await expect(page.getByRole('dialog').getByRole('link', { name: 'Search' })).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(menu).toBeFocused()
  })

  test('document search is hidden below 768px, as in Django, and shown from 768px', async ({ page }) => {
    await ready(page)
    const search = page.getByRole('combobox', { name: 'Document search' })
    await expect(search).toBeHidden()
    await page.setViewportSize({ width: 768, height: 640 })
    await expect(search).toBeVisible()
  })
})

test('the server render is identical with and without a session cookie', async ({ request }) => {
  const anonymous = await (await request.get(HOME_PATH)).text()
  const withCookie = await (await request.get(HOME_PATH, { headers: { cookie: 'sessionid=not-a-real-session; csrftoken=x' } })).text()
  // Ignore the per-request id the dev server embeds for its error overlay.
  const normalise = (html: string) => html.replace(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/g, '<id>')
  expect(normalise(withCookie)).toBe(normalise(anonymous))
})

test('renders without hydration warnings', async ({ page }) => {
  const problems: string[] = []
  page.on('console', (message) => {
    if (message.type() === 'warning' || message.type() === 'error') problems.push(message.text())
  })
  await ready(page)
  expect(problems.filter((text) => /hydrat/i.test(text))).toEqual([])
})

test('survives the WCAG 1.4.12 text spacing overrides without clipping or overflow', async ({ page }) => {
  await ready(page)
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
    await ready(page)
    const toast = page.getByTestId('status-7')
    await expect(toast).toBeVisible()
    await expect(toast.getByRole('link', { name: /Read more/ })).toHaveAttribute('href', '/status/maintenance')
    await page.waitForTimeout(6000) // longer than Reka's default 5s auto-dismiss
    await expect(toast).toBeVisible()
    expect((await axe(page).analyze()).violations).toEqual([])
    await toast.getByRole('button', { name: 'Dismiss' }).click()
    await expect(toast).toHaveCount(0)
    await page.reload()
    await page.waitForLoadState('networkidle')
    await expect(page.getByTestId('status-7')).toHaveCount(0)
  })

  test('shows nothing when there is no notice', async ({ page }) => {
    await page.route(`**${STATUS_LATEST_PATH}`, (route) => route.fulfill({ json: { hasMessage: false } }))
    await ready(page)
    await expect(page.getByTestId('status-7')).toHaveCount(0)
  })
})

test('no API contract warnings are logged in the browser', async ({ page }) => {
  const contract: string[] = []
  page.on('console', (message) => {
    if (message.text().includes('[api contract]')) contract.push(message.text())
  })
  await ready(page)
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
    await ready(page)
    await expect(page.getByRole('link', { name: 'Sign in' })).toHaveCount(0)
    const user = page.getByRole('button', { name: 'area.director' })
    await user.click()
    await expect(page.getByRole('menuitem', { name: 'Sign out' })).toBeVisible()
    await expect(page.getByRole('menuitem', { name: 'AD dashboard' })).toBeVisible()
    await expect(page.locator('form[action="/accounts/logout/"] input[name=csrfmiddlewaretoken]')).toHaveValue('fixture-csrf-token')
    expect((await axe(page).analyze()).violations).toEqual([])
  })

  test('appends per-user items to the Documents menu', async ({ page }) => {
    await ready(page)
    await page.getByRole('button', { name: 'Documents' }).click()
    await expect(page.getByRole('link', { name: 'My tracked docs' })).toBeVisible()
  })
})

test.describe('Groups menu sizing', () => {
  const box = async (page: Page, testId: string) => (await page.getByTestId(testId).boundingBox())!

  test('the group pane is the same height as the parent list for every parent', async ({ page }) => {
    await ready(page)
    await page.getByRole('button', { name: 'Groups' }).click()
    const parents = ['Apps & Realtime', 'Internet', 'Security', 'IAB']
    for (const name of parents) {
      await page.getByRole('link', { name, exact: true }).first().hover()
      await expect(page.getByTestId('group-pane')).toBeVisible()
      const list = await page.locator('[data-reka-navigation-menu] div.min-w-52').boundingBox()
      expect(Math.abs((await box(page, 'group-pane')).height - list!.height), name).toBeLessThanOrEqual(1)
    }
  })

  test('on a short viewport every link in the panel can be reached by scrolling the panel', async ({ page }) => {
    await page.setViewportSize({ width: 1400, height: 500 })
    await ready(page)
    await page.getByRole('button', { name: 'Groups' }).click()
    await page.getByRole('link', { name: 'Security', exact: true }).first().hover()
    await expect(page.getByTestId('group-pane')).toBeVisible()
    const last = page.getByRole('link', { name: 'Non-WG lists' })
    await last.scrollIntoViewIfNeeded()
    await expect(last).toBeInViewport()
  })
})

test('header controls meet the WCAG 2.5.8 minimum target size (24 x 24 CSS px) at every width', async ({ page }) => {
  for (const width of [320, 576, 768, 992, 1200, 1400]) {
    await page.setViewportSize({ width, height: 800 })
    await ready(page)
    const small = await page.evaluate(() =>
      Array.from(document.querySelectorAll<HTMLElement>('header a[href], header button, header input'))
        .map((el) => ({ el, r: el.getBoundingClientRect() }))
        .filter(({ r }) => r.width > 0 && (r.width < 24 || r.height < 24))
        .map(({ el, r }) => `${el.tagName.toLowerCase()} "${(el.textContent || el.getAttribute('aria-label') || '').trim().slice(0, 20)}" ${r.width.toFixed(1)}x${r.height.toFixed(1)}`)
    )
    expect(small, `${width}px`).toEqual([])
  }
})

test('buttons, dropdown controls and menu items show a pointer cursor, as in Django', async ({ page }) => {
  await ready(page)
  const cursor = (locator: ReturnType<Page['locator']>) => locator.evaluate((el) => getComputedStyle(el).cursor)
  expect(await cursor(page.getByRole('button', { name: 'Documents' }))).toBe('pointer')
  await page.getByRole('button', { name: 'User' }).click()
  expect(await cursor(page.getByRole('menuitem').first())).toBe('pointer')
  await page.keyboard.press('Escape')
  await page.getByRole('combobox', { name: 'Document search' }).fill('rfc9000')
  expect(await cursor(page.getByRole('option', { name: 'RFC9000' }))).toBe('pointer')
})

test('declares icons that load', async ({ page, request }) => {
  await ready(page)
  const hrefs = await page.locator('link[rel~="icon"], link[rel="apple-touch-icon"], link[rel="mask-icon"], link[rel="manifest"]').evaluateAll((links) => links.map((l) => (l as HTMLLinkElement).href))
  expect(hrefs.length).toBeGreaterThanOrEqual(5)
  for (const href of hrefs) {
    expect((await request.get(href)).status(), href).toBe(200)
  }
})

for (const colorScheme of ['light', 'dark'] as const) {
  test(`placeholder text meets 4.5:1 contrast (${colorScheme}); axe does not check it`, async ({ browser }) => {
    const page = await (await browser.newContext({ colorScheme })).newPage()
    await ready(page)
    const colors = await page.evaluate(() =>
      Array.from(document.querySelectorAll<HTMLInputElement>('input[placeholder]'))
        .filter((input) => input.getBoundingClientRect().width > 0)
        .map((input) => ({ fg: getComputedStyle(input, '::placeholder').color, bg: getComputedStyle(input).backgroundColor }))
    )
    expect(colors.length).toBeGreaterThan(0)
    for (const { fg, bg } of colors) expect(await contrastRatio(page, fg, bg)).toBeGreaterThanOrEqual(4.5)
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
      expect(style.width).toBeGreaterThanOrEqual(2)
      expect(await contrastRatio(page, style.color, style.background)).toBeGreaterThanOrEqual(3)
    }

    test('search suggestions', async ({ page }) => {
      await page.route(`**${DOC_SEARCH_SUGGESTIONS_PATH}**`, (route) => route.fulfill({ json: [{ id: 1, url: '/doc/a/', text: 'draft-a' }, { id: 2, url: '/doc/b/', text: 'draft-b' }] }))
      await ready(page)
      await page.getByRole('combobox', { name: 'Document search' }).fill('draft')
      await expect(page.getByRole('listbox').getByRole('option')).toHaveCount(2)
      await page.keyboard.press('ArrowDown')
      await expectVisibleIndicator(page, page.getByRole('listbox').locator('[data-highlighted]'))
    })

    test('User menu items', async ({ page }) => {
      await ready(page)
      await page.getByRole('button', { name: 'User' }).focus()
      await page.keyboard.press('ArrowDown')
      await expectVisibleIndicator(page, page.getByRole('menu').locator('[data-highlighted]').first())
    })
  })
}

/** Tabs through the page and returns a description of every focus stop that has no visible indicator. */
const stopsWithoutIndicator = async (page: Page, maxStops = 120): Promise<string[]> => {
  const failures: string[] = []
  let stops = 0
  for (let i = 0; i < maxStops; i++) {
    await page.keyboard.press('Tab')
    const stop = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null
      if (!el || el === document.body) return null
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
        if (!color.endsWith(', 0)') && color !== 'transparent') {
          backdrop = color
          break
        }
      }
      const name = el.getAttribute('aria-label') || el.getAttribute('name') || el.textContent || ''
      const label = `${el.tagName.toLowerCase()} "${name.trim().slice(0, 30)}"`
      return { skip: false as const, repeated, label, outlineStyle: style.outlineStyle, outlineWidth: parseFloat(style.outlineWidth), outlineColor: style.outlineColor, boxShadow: style.boxShadow, backdrop }
    })
    if (!stop || stop.repeated) break
    if (stop.skip) continue
    stops++
    const hasShadow = stop.boxShadow !== 'none'
    const hasOutline = stop.outlineStyle !== 'none' && stop.outlineWidth >= 2
    if (!hasShadow && !hasOutline) {
      failures.push(`${stop.label}: no focus indicator`)
    } else if (!hasShadow && (await contrastRatio(page, stop.outlineColor, stop.backdrop)) < 3) {
      failures.push(`${stop.label}: focus indicator below 3:1`)
    }
  }
  expect(stops, 'focus stops visited').toBeGreaterThan(5)
  return failures
}

for (const colorScheme of ['light', 'dark'] as const) {
  test.describe(`every keyboard focus stop shows a focus indicator (${colorScheme})`, () => {
    test.use({ colorScheme })

    test('home page with the criteria open', async ({ page }) => {
      await ready(page)
      await page.getByText('Additional search criteria').click()
      expect(await stopsWithoutIndicator(page, 200)).toEqual([])
    })

    test('small-screen menu dialog', async ({ page }) => {
      await page.setViewportSize({ width: 320, height: 640 })
      await ready(page)
      await page.getByRole('button', { name: 'Menu' }).click()
      await page.getByRole('dialog').getByRole('button', { name: 'Documents' }).click()
      expect(await stopsWithoutIndicator(page, 60)).toEqual([])
    })
  })
}

test.describe('menu panels stay inside a short viewport and scroll within it (Django does not cap them)', () => {
  const height = 300
  test.use({ viewport: { width: 1400, height } })
  const bottomOf = async (locator: ReturnType<Page['locator']>) => {
    const box = (await locator.boundingBox())!
    return box.y + box.height
  }

  test('Groups and Documents panels', async ({ page }) => {
    await ready(page)
    for (const name of ['Groups', 'Documents']) {
      await page.getByRole('button', { name, exact: true }).click()
      const panel = page.locator('[data-reka-navigation-menu] .absolute.top-full').first()
      await expect(panel).toBeVisible()
      expect(await bottomOf(panel), name).toBeLessThanOrEqual(height)
      await page.keyboard.press('Escape')
    }
  })

  test('User menu', async ({ page }) => {
    await ready(page)
    await page.getByRole('button', { name: 'User' }).click()
    expect(await bottomOf(page.getByRole('menu'))).toBeLessThanOrEqual(height)
  })

  test('search suggestions', async ({ page }) => {
    await page.route(`**${DOC_SEARCH_SUGGESTIONS_PATH}**`, (route) => route.fulfill({ json: Array.from({ length: 30 }, (_, i) => ({ id: i, url: `/doc/${i}/`, text: `draft-example-${i}` })) }))
    await ready(page)
    await page.getByRole('combobox', { name: 'Document search' }).fill('example')
    await expect(page.getByRole('listbox')).toBeVisible()
    expect(await bottomOf(page.getByRole('listbox'))).toBeLessThanOrEqual(height)
  })
})

test('an unknown route shows the site error page with the header, not the Nuxt default', async ({ page }) => {
  const response = await page.goto('/no-such-page/')
  expect(response?.status()).toBe(404)
  await expect(page.getByRole('heading', { level: 1, name: 'Page not found' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Go to the home page' })).toHaveAttribute('href', HOME_PATH)
  await expect(page.locator('header').first()).toBeVisible()
  expect((await axe(page).analyze()).violations).toEqual([])
})
