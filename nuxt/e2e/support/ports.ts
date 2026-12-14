// Ports of the servers that the e2e tests start. playwright.config.ts starts them.
export const MOCK_DJANGO_PORT = 8101
export const NUXT_PORT = 8102

/** The expiry that the e2e Nuxt server gives its cache of the global data. A short one, so the cache tests need seconds and not minutes. */
export const SITE_CACHE_MAX_AGE_SECONDS = 2
