import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { mockProfile } from './support/mock-profile'
import { API_PROFILE_EMAILS_PATH, API_PROFILE_NEW_EMAIL_PATH, PROFILE_PATH } from '../app/utils/urls'

const axe = (page: Page) => new AxeBuilder({ page }).exclude('devframes-onboard').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])

const open = async (page: Page) => {
  await page.goto(PROFILE_PATH)
  await expect(page.getByRole('heading', { name: 'Personal details' })).toBeVisible()
}

test('a signed-out visitor sees the sign-in prompt and no profile', async ({ page }) => {
  await mockProfile(page, { signedIn: false })
  await page.goto(PROFILE_PATH)
  await expect(page.getByRole('heading', { name: 'Sign in required' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Personal details' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Sign in', exact: true }).last()).toHaveAttribute('href', /next=/)
})

test('the page is titled and not indexable', async ({ page }) => {
  await mockProfile(page)
  await open(page)
  await expect(page).toHaveTitle(/Your account/)
  await expect(page.locator('meta[name="robots"]')).toHaveAttribute('content', 'noindex')
})

for (const colorScheme of ['light', 'dark'] as const) {
  test(`has no WCAG A/AA violations (${colorScheme})`, async ({ page }) => {
    await mockProfile(page)
    await page.emulateMedia({ colorScheme })
    await open(page)
    expect((await axe(page).analyze()).violations).toEqual([])
  })
}

test('saving emails sends the CSRF token and confirms', async ({ page }) => {
  const mock = await mockProfile(page)
  await open(page)
  await page.getByRole('radio', { name: 'Primary email old@example.org' }).check()
  await page.getByRole('checkbox', { name: 'Active email old@example.org' }).check()
  await page.getByRole('button', { name: 'Save email changes' }).click()
  await expect(page.getByText('Email changes saved.')).toBeVisible()
  const write = mock.writes.find((w) => w.path === API_PROFILE_EMAILS_PATH)
  expect(write?.body).toEqual({ primary_email: 'old@example.org', active_emails: ['ad@example.com', 'old@example.org'] })
  expect(write?.csrf).toBe('fixture-csrf-token')
})

test('a failed save shows a focused error summary linked to the field', async ({ page }) => {
  const mock = await mockProfile(page)
  await open(page)
  mock.failNext('/api/my/v1/profile/details/', [{ code: 'invalid', detail: 'Enter a valid name.', attr: 'name' }])
  await page.getByRole('button', { name: 'Save personal details' }).click()
  const summary = page.getByRole('alert').filter({ hasText: 'There is a problem' })
  await expect(summary).toBeFocused()
  await summary.getByRole('link', { name: 'Enter a valid name.' }).click()
  await expect(page.getByLabel('Full name')).toBeFocused()
  await expect(page.getByLabel('Full name')).toHaveAttribute('aria-invalid', 'true')
  expect((await axe(page).analyze()).violations).toEqual([])
})

test('the add-email dialog traps focus, sends the address and returns focus', async ({ page }) => {
  const mock = await mockProfile(page)
  await open(page)
  const trigger = page.getByRole('button', { name: 'Add another email address' })
  await trigger.click()
  const dialog = page.getByRole('dialog', { name: 'Add an email address' })
  await expect(dialog).toBeVisible()
  expect((await axe(page).analyze()).violations).toEqual([])
  await dialog.getByLabel('Email address 1').fill('new@example.com')
  await dialog.getByRole('button', { name: 'Send confirmation email' }).click()
  await expect(dialog.getByRole('status')).toContainText('new@example.com')
  expect(mock.writes.find((w) => w.path === API_PROFILE_NEW_EMAIL_PATH)?.body).toEqual({ addresses: ['new@example.com'] })
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(trigger).toBeFocused()
})

test('the page reflows at 320px without horizontal scrolling', async ({ page }) => {
  await mockProfile(page)
  await page.setViewportSize({ width: 320, height: 800 })
  await open(page)
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(overflow).toBeLessThanOrEqual(0)
})

test('the "On this page" list names every section heading, in page order', async ({ page }) => {
  await mockProfile(page)
  await open(page)
  const headings = await page.locator('main [id$="-heading"]').allTextContents()
  const links = await page.getByRole('navigation', { name: 'On this page' }).getByRole('link').allTextContents()
  expect(links.map((text) => text.trim())).toEqual(headings)
})

test('Role emails is an h3 inside Email addresses, and the list shows the same hierarchy', async ({ page }) => {
  await mockProfile(page)
  await page.setViewportSize({ width: 1400, height: 900 })
  await open(page)
  await expect(page.locator('#roles-heading')).toHaveJSProperty('tagName', 'H3')
  expect(await page.locator('#emails #roles').count()).toBe(1)
  const nav = page.getByRole('navigation', { name: 'On this page' })
  const parent = nav.locator('li').filter({ has: page.getByRole('link', { name: 'Email addresses', exact: true }) }).first()
  await expect(parent.locator('ul').getByRole('link', { name: 'Role emails' })).toBeVisible()
  // No heading level is skipped.
  const levels = await page.locator('main h1, main h2, main h3, main h4').evaluateAll((els) => els.map((el) => Number(el.tagName[1])))
  levels.reduce((previous, level) => {
    expect(level).toBeLessThanOrEqual(previous + 1)
    return level
  })
})

test('choosing a list entry scrolls to the section below the fixed header and marks it current', async ({ page }) => {
  await mockProfile(page)
  await page.setViewportSize({ width: 1400, height: 700 })
  await open(page)
  const nav = page.getByRole('navigation', { name: 'On this page' })
  await nav.getByRole('link', { name: 'NomCom' }).click()
  await expect(nav.getByRole('link', { name: 'NomCom' })).toHaveAttribute('aria-current', 'location')
  const headingTop = await page.locator('#nomcom-heading').evaluate((el) => el.getBoundingClientRect().top)
  const headerBottom = await page.locator('header').first().evaluate((el) => el.getBoundingClientRect().bottom)
  expect(headingTop).toBeGreaterThanOrEqual(headerBottom)
})

test('the list stays in view while scrolling on a wide screen', async ({ page }) => {
  await mockProfile(page)
  await page.setViewportSize({ width: 1400, height: 700 })
  await open(page)
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
  await expect(page.getByRole('navigation', { name: 'On this page' }).getByRole('link').first()).toBeInViewport()
})

test('on a narrow screen the list is a disclosure above the content', async ({ page }) => {
  await mockProfile(page)
  await page.setViewportSize({ width: 400, height: 800 })
  await open(page)
  const toggle = page.getByRole('button', { name: 'On this page' })
  const link = page.getByRole('navigation', { name: 'On this page' }).getByRole('link', { name: 'NomCom' })
  await expect(link).toBeHidden()
  await toggle.click()
  await expect(toggle).toHaveAttribute('aria-expanded', 'true')
  await link.click()
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await expect(page.locator('#nomcom-heading')).toBeInViewport()
})

test('scrolling by hand marks the section in view as current', async ({ page }) => {
  await mockProfile(page)
  await page.setViewportSize({ width: 1400, height: 700 })
  await open(page)
  const nav = page.getByRole('navigation', { name: 'On this page' })
  await page.locator('#details').scrollIntoViewIfNeeded()
  await page.mouse.wheel(0, 200)
  await expect(nav.getByRole('link', { name: 'Personal details' })).toHaveAttribute('aria-current', 'location')
})

test('the deactivation notice sits beside the add-email button, and checkable controls show a pointer', async ({ page }) => {
  await mockProfile(page)
  await open(page)
  const add = page.getByRole('button', { name: 'Add another email address' })
  const notice = page.getByText('Email addresses cannot be deleted, only deactivated.')
  const [addBox, noticeBox] = [await add.boundingBox(), await notice.boundingBox()]
  expect(Math.abs(addBox!.y + addBox!.height / 2 - (noticeBox!.y + noticeBox!.height / 2))).toBeLessThan(addBox!.height)
  expect(noticeBox!.x).toBeLessThan(addBox!.x)
  for (const control of [page.getByRole('radio').first(), page.getByRole('checkbox').first(), page.getByLabel('he/him')]) {
    expect(await control.evaluate((el) => getComputedStyle(el).cursor)).toBe('pointer')
  }
})

test('description terms have a fixed width, and values start at the same place in every row', async ({ page }) => {
  await mockProfile(page)
  await page.setViewportSize({ width: 1400, height: 900 })
  await open(page)
  const terms = page.locator('#signin dt')
  const widths = await terms.evaluateAll((els) => els.map((el) => el.getBoundingClientRect().width))
  expect(widths[0]).toBeLessThanOrEqual(192)
  expect(new Set(widths).size).toBe(1)
  const starts = await page.locator('#signin dd').evaluateAll((els) => els.map((el) => Math.round(el.getBoundingClientRect().left)))
  expect(new Set(starts).size).toBe(1)
})

test('a textarea resizes vertically only and keeps a minimum height', async ({ page }) => {
  await mockProfile(page)
  await open(page)
  const biography = page.getByLabel('Biography')
  expect(await biography.evaluate((el) => getComputedStyle(el).resize)).toBe('vertical')
  // Shrinking it as far as possible leaves at least 2em.
  await biography.evaluate((el) => {
    el.setAttribute('rows', '1')
    ;(el as HTMLElement).style.height = '0px'
  })
  const [height, fontSize] = await biography.evaluate((el) => [el.getBoundingClientRect().height, parseFloat(getComputedStyle(el).fontSize)])
  expect(height).toBeGreaterThanOrEqual(2 * fontSize)
})

test('while the profile loads a centered spinner is shown, labelled for screen readers', async ({ page }) => {
  await mockProfile(page)
  await page.route('**/api/my/v1/profile.json', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 1500))
    await route.fallback()
  })
  await page.goto(PROFILE_PATH)
  const spinner = page.getByRole('status').filter({ hasText: 'Loading your profile' })
  await expect(spinner).toBeAttached()
  const svg = spinner.locator('svg')
  await expect(svg).toBeVisible()
  const [box, main] = [await svg.boundingBox(), await page.locator('main').boundingBox()]
  expect(Math.abs(box!.x + box!.width / 2 - (main!.x + main!.width / 2))).toBeLessThanOrEqual(2)
  expect((await axe(page).analyze()).violations).toEqual([])
  await expect(page.getByRole('heading', { name: 'Personal details' })).toBeVisible()
})

test('the sign-in check and the profile load show their spinner in the same place', async ({ page }) => {
  await mockProfile(page)
  const delay = (pattern: string) =>
    page.route(pattern, async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 1500))
      await route.fallback()
    })
  await delay('**/api/my/v1/header.json')
  await delay('**/api/my/v1/profile.json')
  await page.goto(PROFILE_PATH)
  // The container is measured, because the rotating svg's own box changes with its angle.
  const check = page.getByRole('status').filter({ hasText: 'Checking your sign-in' })
  await expect(check).toBeVisible()
  const first = await check.boundingBox()
  const load = page.getByRole('status').filter({ hasText: 'Loading your profile' })
  await expect(load).toBeVisible()
  const second = await load.boundingBox()
  expect(second).toEqual(first)
  await expect(page.getByRole('heading', { name: 'Personal details' })).toBeVisible()
})
