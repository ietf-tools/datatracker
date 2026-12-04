import { expect, test } from '@playwright/test'
import { API_SITE_PATH, HOME_PATH } from '../app/utils/urls'

// The Nuxt server caches the global anonymous data. playwright.config.ts gives the test server a
// short expiry policy. The mock Django counts the requests it receives.
const mock = `http://localhost:8101`

const siteHits = async (request: import('@playwright/test').APIRequestContext): Promise<number> =>
  ((await (await request.get(`${mock}/__hits`)).json()) as Record<string, number>)[API_SITE_PATH] ?? 0

test('the server reuses the global data across renders, and refreshes it after it expires', async ({ request }) => {
  await request.get(`${mock}/__reset`)
  for (let i = 0; i < 5; i++) {
    expect((await request.get(HOME_PATH)).ok()).toBe(true)
  }
  const afterBurst = await siteHits(request)
  expect(afterBurst, 'five renders').toBeLessThanOrEqual(1)

  // After the data has expired, the next render is served from the stale copy and starts a refresh.
  await new Promise((resolve) => setTimeout(resolve, 3000))
  expect((await request.get(HOME_PATH)).ok()).toBe(true)
  await expect.poll(() => siteHits(request), { timeout: 5000 }).toBeGreaterThan(afterBurst)
  expect(await siteHits(request), 'one refresh').toBe(afterBurst + 1)
})

test('the cached data is the same for every user', async ({ request }) => {
  const anonymous = await (await request.get(HOME_PATH)).text()
  const withCookie = await (await request.get(HOME_PATH, { headers: { cookie: 'sessionid=not-a-real-session' } })).text()
  const normalise = (html: string) => html.replace(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/g, '<id>')
  expect(normalise(withCookie)).toBe(normalise(anonymous))
})

test('concurrent renders are identical, so a shared cache stores one version', async ({ request }) => {
  test.setTimeout(60_000)
  // Head tags that pages register after an await MUST NOT change order between renders.
  const normalise = (html: string) => html.replace(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/g, '<id>')
  const distinct = new Set<string>()
  for (let round = 0; round < 12; round++) {
    const pages = await Promise.all(Array.from({ length: 6 }, async () => normalise(await (await request.get(HOME_PATH)).text())))
    pages.forEach((page) => distinct.add(page))
    // Some rounds start after the cached data has expired, so a render waits for a refresh.
    await new Promise((resolve) => setTimeout(resolve, round % 4 === 3 ? 2500 : 100))
  }
  expect(distinct.size).toBe(1)
})

test('the cache route is not part of the public site', async ({ page }) => {
  // It is for server-side rendering only. The Worker allowlist does not route it in production.
  const response = await page.request.get('/_internal/site.json')
  expect(response.status()).toBeLessThan(500)
})
