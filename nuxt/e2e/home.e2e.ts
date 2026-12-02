import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { DOC_SEARCH_PATH, HOME_PATH } from '../app/utils/urls'

const axe = (page: Page) => new AxeBuilder({ page }).exclude('devframes-onboard').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])

/** Serves a stub for the Django search page and returns the query it was asked for. */
const captureSearch = async (page: Page) => {
  let query: URLSearchParams | undefined
  await page.route(`**${DOC_SEARCH_PATH}**`, (route) => {
    query = new URL(route.request().url()).searchParams
    return route.fulfill({ status: 200, contentType: 'text/html', body: '<title>results</title>' })
  })
  return () => query
}

const open = async (page: Page) => {
  await page.goto(HOME_PATH)
  await page.waitForLoadState('networkidle')
  await page.getByText('Additional search criteria').click()
}

for (const colorScheme of ['light', 'dark'] as const) {
  test(`home page has no WCAG A/AA violations, criteria open (${colorScheme})`, async ({ browser }) => {
    const page = await (await browser.newContext({ colorScheme })).newPage()
    await open(page)
    expect((await axe(page).analyze()).violations).toEqual([])
  })
}

test('has one h1, a labelled search landmark, and labelled controls', async ({ page }) => {
  await open(page)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Datatracker')
  await expect(page.getByRole('search', { name: 'IETF Document Search' })).toBeVisible()
  await expect(page.getByRole('textbox', { name: 'Document name, title or RFC number' })).toBeVisible()
  for (const name of ['Author or affiliation name', 'WG', 'Area', 'AD', 'IESG state', 'IRTF state', 'Stream']) {
    await expect(page.getByRole('radio', { name, exact: true }), name).toBeVisible()
  }
  await expect(page.getByRole('combobox', { name: 'Area' })).toBeVisible()
  await expect(page.getByRole('combobox', { name: 'IESG substate' })).toBeVisible()
})

test('submits the same query parameters as the Django form', async ({ page }) => {
  const query = await captureSearch(page)
  await open(page)
  await page.getByRole('textbox', { name: 'Document name, title or RFC number' }).fill('rfc9000')
  await page.getByRole('checkbox', { name: 'Slides' }).check()
  await page.getByRole('combobox', { name: 'Area' }).selectOption({ index: 1 })
  await page.getByRole('button', { name: 'Search' }).last().click()
  await page.waitForURL(`**${DOC_SEARCH_PATH}**`)
  const params = query()!
  expect(params.get('name')).toBe('rfc9000')
  expect(params.get('by')).toBe('area')
  expect(params.get('area')).toMatch(/^\d+$/)
  expect(params.getAll('doctypes')).toEqual(['slides'])
  expect(params.get('rfcs')).toBe('on')
  expect(params.get('activedrafts')).toBe('on')
  expect(params.has('olddrafts')).toBe(false)
})

test('editing a field selects its radio button, and Clear restores the defaults', async ({ page }) => {
  await open(page)
  const wg = page.getByRole('radio', { name: 'WG', exact: true })
  await expect(wg).toBeChecked()
  await page.getByRole('textbox', { name: 'Author or affiliation name' }).fill('Smith')
  await expect(page.getByRole('radio', { name: 'Author or affiliation name' })).toBeChecked()
  await page.getByRole('combobox', { name: 'Stream' }).selectOption({ index: 1 })
  await expect(page.getByRole('radio', { name: 'Stream', exact: true })).toBeChecked()
  await page.getByRole('button', { name: 'Clear' }).click()
  await expect(wg).toBeChecked()
  await expect(page.getByRole('textbox', { name: 'Author or affiliation name' })).toHaveValue('')
})

test('the criteria disclosure works from the keyboard', async ({ page }) => {
  await page.goto(HOME_PATH)
  await page.waitForLoadState('networkidle')
  const summary = page.getByText('Additional search criteria')
  await summary.focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('checkbox', { name: 'RFC', exact: true })).toBeVisible()
  await page.keyboard.press('Space')
  await expect(page.getByRole('checkbox', { name: 'RFC', exact: true })).toBeHidden()
})

test('works without JavaScript', async ({ browser }) => {
  const page = await (await browser.newContext({ javaScriptEnabled: false })).newPage()
  const query = await captureSearch(page)
  await page.goto(HOME_PATH)
  await page.getByText('Additional search criteria').click()
  await page.getByRole('textbox', { name: 'Document name, title or RFC number' }).fill('quic')
  await page.getByRole('radio', { name: 'Author or affiliation name' }).check()
  await page.getByRole('textbox', { name: 'Author or affiliation name' }).fill('Iyengar')
  await page.getByRole('button', { name: 'Search' }).last().click()
  await page.waitForURL(`**${DOC_SEARCH_PATH}**`)
  expect(query()!.get('name')).toBe('quic')
  expect(query()!.get('by')).toBe('author')
  expect(query()!.get('author')).toBe('Iyengar')
})

test('reflows at 320px with no horizontal scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 })
  await open(page)
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(overflow).toBeLessThanOrEqual(0)
})

test('the criteria disclosure and selects show a pointer cursor', async ({ page }) => {
  await open(page)
  for (const locator of [page.getByText('Additional search criteria'), page.getByRole('combobox', { name: 'Area' }), page.getByRole('button', { name: 'Clear' })]) {
    expect(await locator.evaluate((el) => getComputedStyle(el).cursor)).toBe('pointer')
  }
})
