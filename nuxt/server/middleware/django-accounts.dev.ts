import { isNuxtOwnedHref } from '../../app/utils/routes'
import { ACCOUNTS_PATH_PREFIX } from '../../app/utils/urls'

// Development only (the .dev suffix). Sends the /accounts/ routes that Django owns to Django, as the
// Cloudflare Worker does in production, and leaves the routes that Nuxt owns to Nuxt. Django rejects
// a POST whose Origin differs from its Host, so the Origin is Django's.
export default defineEventHandler((event) => {
  const url = getRequestURL(event)
  if (!url.pathname.startsWith(ACCOUNTS_PATH_PREFIX) || isNuxtOwnedHref(url.pathname)) {
    return
  }
  const { djangoOrigin } = useRuntimeConfig(event)
  return proxyRequest(event, `${djangoOrigin}${url.pathname}${url.search}`, { headers: { origin: djangoOrigin } })
})
