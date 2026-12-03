import { zSiteResponse } from '../../../app/api/generated/zod.gen'
import { validateContract } from '../../../app/api/validate'
import { API_SITE_PATH } from '../../../app/utils/urls'

// Serves the global anonymous data to server-side rendering from a cache that all requests share,
// so most renders do not call Django. Within `maxAge` the cached data is used as is. Up to
// `staleMaxAge` it is served stale while a refresh runs in the background. Beyond that the request
// waits for Django. The route path MUST match INTERNAL_SITE_PATH in app/utils/urls.ts. It is not
// served to browsers, and the fetch does not forward cookies.
const { siteCache } = useRuntimeConfig()

export default defineCachedEventHandler(
  async (event) => {
    const { apiBase } = useRuntimeConfig(event)
    const data = await $fetch<unknown>(`${apiBase}${API_SITE_PATH}`)
    return validateContract(zSiteResponse, data, API_SITE_PATH)
  },
  { name: 'site', maxAge: siteCache.maxAge, staleMaxAge: siteCache.staleMaxAge, swr: true }
)
