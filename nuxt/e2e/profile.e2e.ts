import type { Page } from '@playwright/test'
import { expect, test } from './support/test'
import { createAxeBuilder } from './support/axe'
import { mockProfile } from './support/mock-profile'
import { DESKTOP_SHORT_VIEWPORT, DESKTOP_VIEWPORT, NARROW_VIEWPORT, REFLOW_VIEWPORT } from './support/viewports'
import { API_MY_HEADER_PATH, API_PROFILE_DETAILS_PATH, API_PROFILE_EMAILS_PATH, API_PROFILE_NEW_EMAIL_PATH, API_PROFILE_PATH, PROFILE_PATH } from '../app/utils/urls'
import { measureBoundingBox } from './support/measureBoundingBox'

/** The message of the browser for a request that the mock answers with a 400 on purpose. */
const BAD_REQUEST_RESOURCE_PATTERN = /status of 400/
/** The query parameter that returns a person to the page after sign-in. */
const NEXT_PARAMETER_PATTERN = /next=/
/** The title of the profile page. */
const ACCOUNT_TITLE_PATTERN = /Your account/

/** How long the mocked requests are held, so the spinner can be observed. */
const SLOW_RESPONSE_MS = 1500
/** Scroll distance of one manual mouse wheel gesture, in px. */
const WHEEL_SCROLL_PX = 200
/** The widest a description term may be, in CSS px. */
const MAX_TERM_WIDTH_PX = 192
/** The shortest a textarea may shrink to, in em. */
const MIN_TEXTAREA_HEIGHT_EM = 2
/** Allowed offset of the spinner from the center of its container, in CSS px. */
const SPINNER_CENTER_TOLERANCE_PX = 2

const openProfilePage = async (page: Page) => {
  await page.goto(PROFILE_PATH)
  await expect(page.getByRole('heading', { name: 'Personal details' })).toBeVisible()
}

test('a signed-out visitor sees the sign-in prompt and no profile', async ({ page }) => {
  await mockProfile(page, { signedIn: false })
  await page.goto(PROFILE_PATH)
  await expect(page.getByRole('heading', { name: 'Sign in required' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Personal details' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Sign in', exact: true }).last()).toHaveAttribute('href', NEXT_PARAMETER_PATTERN)
})

test('the page is titled and not indexable', async ({ page }) => {
  await mockProfile(page)
  await openProfilePage(page)
  await expect(page).toHaveTitle(ACCOUNT_TITLE_PATTERN)
  await expect(page.locator('meta[name="robots"]')).toHaveAttribute('content', 'noindex')
})

for (const colorScheme of ['light', 'dark'] as const) {
  test(`has no WCAG A/AA violations (${colorScheme})`, async ({ page }) => {
    await mockProfile(page)
    await page.emulateMedia({ colorScheme })
    await openProfilePage(page)
    expect((await createAxeBuilder(page).analyze()).violations).toEqual([])
  })
}

test('saving emails sends the CSRF token and confirms', async ({ page }) => {
  const mock = await mockProfile(page)
  await openProfilePage(page)
  await page.getByRole('radio', { name: 'Primary email old@example.org' }).check()
  await page.getByRole('checkbox', { name: 'Active email old@example.org' }).check()
  await page.getByRole('button', { name: 'Save email changes' }).click()
  await expect(page.getByText('Email changes saved.')).toBeVisible()
  const write = mock.writes.find((w) => w.path === API_PROFILE_EMAILS_PATH)
  expect(write?.body).toEqual({ primary_email_address: 'old@example.org', active_email_addresses: ['ad@example.com', 'old@example.org'] })
  expect(write?.csrf).toBe('fixture-csrf-token')
})

test('a failed save shows a focused error summary linked to the field', async ({ page, allowBrowserError }) => {
  allowBrowserError(BAD_REQUEST_RESOURCE_PATTERN)
  const mock = await mockProfile(page)
  await openProfilePage(page)
  mock.failNext(API_PROFILE_DETAILS_PATH, [{ code: 'invalid', detail: 'Enter a valid name.', attr: 'name' }])
  await page.getByRole('button', { name: 'Save personal details' }).click()
  const summary = page.getByRole('alert').filter({ hasText: 'There is a problem' })
  await expect(summary).toBeFocused()
  await summary.getByRole('link', { name: 'Enter a valid name.' }).click()
  await expect(page.getByLabel('Full name')).toBeFocused()
  await expect(page.getByLabel('Full name')).toHaveAttribute('aria-invalid', 'true')
  expect((await createAxeBuilder(page).analyze()).violations).toEqual([])
})

test('the add-email dialog traps focus, sends the address and returns focus', async ({ page }) => {
  const mock = await mockProfile(page)
  await openProfilePage(page)
  const trigger = page.getByRole('button', { name: 'Add another email address' })
  await trigger.click()
  const dialog = page.getByRole('dialog', { name: 'Add an email address' })
  await expect(dialog).toBeVisible()
  expect((await createAxeBuilder(page).analyze()).violations).toEqual([])
  await dialog.getByLabel('Email address 1').fill('new@example.com')
  await dialog.getByRole('button', { name: 'Send confirmation email' }).click()
  await expect(dialog.getByRole('status')).toContainText('new@example.com')
  expect(mock.writes.find((w) => w.path === API_PROFILE_NEW_EMAIL_PATH)?.body).toEqual({ addresses: ['new@example.com'] })
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(trigger).toBeFocused()
})

test('a failed add-email request shows a focused error summary with a heading in the dialog', async ({ page, allowBrowserError }) => {
  allowBrowserError(BAD_REQUEST_RESOURCE_PATTERN)
  const mock = await mockProfile(page)
  await openProfilePage(page)
  await page.getByRole('button', { name: 'Add another email address' }).click()
  const dialog = page.getByRole('dialog', { name: 'Add an email address' })
  mock.failNext(API_PROFILE_NEW_EMAIL_PATH, [{ code: 'invalid', detail: 'Enter a valid email address.', attr: 'addresses' }])
  await dialog.getByLabel('Email address 1').fill('not-an-address')
  await dialog.getByRole('button', { name: 'Send confirmation email' }).click()
  const summary = dialog.getByRole('alert').filter({ hasText: 'There is a problem' })
  await expect(summary).toBeFocused()
  await expect(summary.getByRole('heading', { level: 3, name: 'There is a problem' })).toBeVisible()
})

test('the page reflows at 320px without horizontal scrolling', async ({ page }) => {
  await mockProfile(page)
  await page.setViewportSize(REFLOW_VIEWPORT)
  await openProfilePage(page)
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(overflow).toBeLessThanOrEqual(0)
})

test('the "On this page" list names every section heading, in page order', async ({ page }) => {
  await mockProfile(page)
  await openProfilePage(page)
  const headings = await page.locator('main [id$="-heading"]').allTextContents()
  const links = await page.getByRole('navigation', { name: 'On this page' }).getByRole('link').allTextContents()
  expect(links.map((text) => text.trim())).toEqual(headings)
})

test('Role emails is an h3 inside Email addresses, and the list shows the same hierarchy', async ({ page }) => {
  await mockProfile(page)
  await page.setViewportSize(DESKTOP_VIEWPORT)
  await openProfilePage(page)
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
  await page.setViewportSize(DESKTOP_SHORT_VIEWPORT)
  await openProfilePage(page)
  const nav = page.getByRole('navigation', { name: 'On this page' })
  await nav.getByRole('link', { name: 'NomCom' }).click()
  await expect(nav.getByRole('link', { name: 'NomCom' })).toHaveAttribute('aria-current', 'location')
  const headingTop = await page.locator('#nomcom-heading').evaluate((el) => el.getBoundingClientRect().top)
  const headerBottom = await page.locator('header').first().evaluate((el) => el.getBoundingClientRect().bottom)
  expect(headingTop).toBeGreaterThanOrEqual(headerBottom)
})

test('the list stays in view while scrolling on a wide screen', async ({ page }) => {
  await mockProfile(page)
  await page.setViewportSize(DESKTOP_SHORT_VIEWPORT)
  await openProfilePage(page)
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
  await expect(page.getByRole('navigation', { name: 'On this page' }).getByRole('link').first()).toBeInViewport()
})

test('on a narrow screen the list is a disclosure above the content', async ({ page }) => {
  await mockProfile(page)
  await page.setViewportSize(NARROW_VIEWPORT)
  await openProfilePage(page)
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
  await page.setViewportSize(DESKTOP_SHORT_VIEWPORT)
  await openProfilePage(page)
  const nav = page.getByRole('navigation', { name: 'On this page' })
  await page.locator('#details').scrollIntoViewIfNeeded()
  await page.mouse.wheel(0, WHEEL_SCROLL_PX)
  await expect(nav.getByRole('link', { name: 'Personal details' })).toHaveAttribute('aria-current', 'location')
})

test('the deactivation notice sits beside the add-email button, and checkable controls show a pointer', async ({ page }) => {
  await mockProfile(page)
  await openProfilePage(page)
  const add = page.getByRole('button', { name: 'Add another email address' })
  const notice = page.getByText('Email addresses cannot be deleted, only deactivated.')
  const addBox = await measureBoundingBox(add)
  const noticeBox = await measureBoundingBox(notice)
  const addCenterY = addBox.y + addBox.height / 2
  const noticeCenterY = noticeBox.y + noticeBox.height / 2
  expect(Math.abs(addCenterY - noticeCenterY)).toBeLessThan(addBox.height)
  expect(noticeBox.x).toBeLessThan(addBox.x)
  for (const control of [page.getByRole('radio').first(), page.getByRole('checkbox').first(), page.getByLabel('he/him')]) {
    expect(await control.evaluate((el) => getComputedStyle(el).cursor)).toBe('pointer')
  }
})

test('description terms have a fixed width, and values start at the same place in every row', async ({ page }) => {
  await mockProfile(page)
  await page.setViewportSize(DESKTOP_VIEWPORT)
  await openProfilePage(page)
  const terms = page.locator('#signin dt')
  const widths = await terms.evaluateAll((els) => els.map((el) => el.getBoundingClientRect().width))
  expect(widths[0]).toBeLessThanOrEqual(MAX_TERM_WIDTH_PX)
  expect(new Set(widths).size).toBe(1)
  const starts = await page.locator('#signin dd').evaluateAll((els) => els.map((el) => Math.round(el.getBoundingClientRect().left)))
  expect(new Set(starts).size).toBe(1)
})

test('a textarea resizes vertically only and keeps a minimum height', async ({ page }) => {
  await mockProfile(page)
  await openProfilePage(page)
  const biography = page.getByLabel('Biography')
  expect(await biography.evaluate((el) => getComputedStyle(el).resize)).toBe('vertical')
  // Shrinking it as far as possible leaves at least 2em.
  await biography.evaluate((el) => {
    el.setAttribute('rows', '1')
    if (!(el instanceof HTMLElement)) {
      return
    }
    el.style.height = '0px'
  })
  const [height, fontSize] = await biography.evaluate((el) => [el.getBoundingClientRect().height, parseFloat(getComputedStyle(el).fontSize)])
  expect(height).toBeGreaterThanOrEqual(MIN_TEXTAREA_HEIGHT_EM * fontSize)
})

test('while the profile loads a centered spinner is shown', async ({ page }) => {
  await mockProfile(page)
  await page.route(`**${API_PROFILE_PATH}`, async (route) => {
    await new Promise((resolve) => setTimeout(resolve, SLOW_RESPONSE_MS))
    await route.fallback()
  })
  await page.goto(PROFILE_PATH)
  const spinner = page.locator('main [data-spinner]')
  await expect(spinner).toBeAttached()
  const svg = spinner.locator('svg')
  await expect(svg).toBeVisible()
  const box = await measureBoundingBox(svg)
  const main = await measureBoundingBox(page.locator('main'))
  const spinnerCenterX = box.x + box.width / 2
  const mainCenterX = main.x + main.width / 2
  expect(Math.abs(spinnerCenterX - mainCenterX)).toBeLessThanOrEqual(SPINNER_CENTER_TOLERANCE_PX)
  expect((await createAxeBuilder(page).analyze()).violations).toEqual([])
  await expect(page.getByRole('heading', { name: 'Personal details' })).toBeVisible()
})

test('the sign-in check and the profile load show their spinner in the same place', async ({ page }) => {
  await mockProfile(page)
  const delay = (pattern: string) =>
    page.route(pattern, async (route) => {
      await new Promise((resolve) => setTimeout(resolve, SLOW_RESPONSE_MS))
      await route.fallback()
    })
  await delay(`**${API_MY_HEADER_PATH}`)
  await delay(`**${API_PROFILE_PATH}`)
  await page.goto(PROFILE_PATH)
  const spinner = page.locator('main [data-spinner]')
  await expect(spinner).toBeVisible()
  const first = await spinner.boundingBox()
  // The profile request starts after the sign-in check, so the second spinner is showing.
  await page.waitForRequest(`**${API_PROFILE_PATH}`)
  await expect(spinner).toBeVisible()
  const second = await spinner.boundingBox()
  expect(second).toEqual(first)
  await expect(page.getByRole('heading', { name: 'Personal details' })).toBeVisible()
})
