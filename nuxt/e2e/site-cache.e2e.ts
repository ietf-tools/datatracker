import { expect, test } from './support/test'
import { z } from 'zod'
import { HTTP_STATUS } from '../app/utils/http'
import { API_SITE_PATH, HOME_PATH, INTERNAL_SITE_PATH } from '../app/utils/urls'
import { normaliseIds } from './support/normalise'
import { MOCK_DJANGO_PORT, SITE_CACHE_MAX_AGE_SECONDS } from './support/ports'

// The Nuxt server caches the global anonymous data. playwright.config.ts gives the test server a
// short expiry policy. The mock Django counts the requests it receives.
const mockDjangoOrigin = `http://localhost:${MOCK_DJANGO_PORT}`

const MS_PER_SECOND = 1000
const SITE_CACHE_MAX_AGE_MS = SITE_CACHE_MAX_AGE_SECONDS * MS_PER_SECOND
/** How long after the expiry a test waits, so the entry is certainly stale. */
const EXPIRY_MARGIN_MS = 1000
/** A wait that crosses the cache expiry, with a margin. */
const PAST_EXPIRY_WAIT_MS = SITE_CACHE_MAX_AGE_MS + EXPIRY_MARGIN_MS
/** The wait between rounds that crosses the cache expiry. */
const ROUND_PAST_EXPIRY_WAIT_MS = 2500
/** How long to wait for the background refresh to reach the mock Django. */
const REFRESH_TIMEOUT_MS = 5000
/** Renders in a row that the cache MUST serve with at most one fetch. */
const BURST_RENDERS = 5
/** Rounds of concurrent renders, and renders per round. */
const CONCURRENT_ROUNDS = 12
const CONCURRENT_RENDERS = 6
/** Every this many rounds, the round waits past the cache expiry before the next. */
const ROUNDS_BETWEEN_EXPIRY_WAITS = 4
/** A short pause between rounds that stay within the cache lifetime. */
const ROUND_PAUSE_MS = 100
/** Time allowed for the concurrent-render test, which waits past the expiry several times. */
const CONCURRENT_TEST_TIMEOUT_MS = 60_000

const hitCountsSchema = z.record(z.string(), z.number())

const countSiteHits = async (request: import('@playwright/test').APIRequestContext): Promise<number> => {
  const response = await request.get(`${mockDjangoOrigin}/__hits`)
  return hitCountsSchema.parse(await response.json())[API_SITE_PATH] ?? 0
}

test('the server reuses the global data across renders, and refreshes it after it expires', async ({ request }) => {
  await request.get(`${mockDjangoOrigin}/__reset`)
  for (let i = 0; i < BURST_RENDERS; i++) {
    expect((await request.get(HOME_PATH)).ok()).toBe(true)
  }
  const afterBurst = await countSiteHits(request)
  expect(afterBurst, `${BURST_RENDERS} renders`).toBeLessThanOrEqual(1)

  // After the data has expired, the next render is served from the stale copy and starts a refresh.
  await new Promise((resolve) => setTimeout(resolve, PAST_EXPIRY_WAIT_MS))
  expect((await request.get(HOME_PATH)).ok()).toBe(true)
  await expect.poll(() => countSiteHits(request), { timeout: REFRESH_TIMEOUT_MS }).toBeGreaterThan(afterBurst)
  expect(await countSiteHits(request), 'one refresh').toBe(afterBurst + 1)
})

test('the cached data is the same for every user', async ({ request }) => {
  const anonymous = await (await request.get(HOME_PATH)).text()
  const withCookie = await (await request.get(HOME_PATH, { headers: { cookie: 'sessionid=not-a-real-session' } })).text()
  expect(normaliseIds(withCookie)).toBe(normaliseIds(anonymous))
})

test('concurrent renders are identical, so a shared cache stores one version', async ({ request }) => {
  test.setTimeout(CONCURRENT_TEST_TIMEOUT_MS)
  // Head tags that pages register after an await MUST NOT change order between renders.
  const distinct = new Set<string>()
  for (let round = 0; round < CONCURRENT_ROUNDS; round++) {
    const pages = await Promise.all(Array.from({ length: CONCURRENT_RENDERS }, async () => normaliseIds(await (await request.get(HOME_PATH)).text())))
    pages.forEach((page) => distinct.add(page))
    // Some rounds start after the cached data has expired, so a render waits for a refresh.
    await new Promise((resolve) => setTimeout(resolve, round % ROUNDS_BETWEEN_EXPIRY_WAITS === ROUNDS_BETWEEN_EXPIRY_WAITS - 1 ? ROUND_PAST_EXPIRY_WAIT_MS : ROUND_PAUSE_MS))
  }
  expect(distinct.size).toBe(1)
})

test('the cache route is not part of the public site', async ({ page }) => {
  // It is for server-side rendering only. The Worker allowlist does not route it in production.
  const response = await page.request.get(INTERNAL_SITE_PATH)
  expect(response.status()).toBeLessThan(HTTP_STATUS.serverErrorMin)
})
