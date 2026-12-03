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
