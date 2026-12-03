import { HOME_PATH, PROFILE_PATH, SITE_MENU_PATH } from './urls'

// Routes served by Nuxt. Links to any other route MUST be plain <a>, because Django serves it.
// This list MUST stay in sync with the Cloudflare Worker allowlist.
export const nuxtOwnedRoutes: readonly string[] = [HOME_PATH, SITE_MENU_PATH, PROFILE_PATH]

/** A route matches with or without a trailing slash, as in the router. */
const normalize = (path: string): string => {
  if (path.length > 1 && path.endsWith('/')) {
    return path.slice(0, -1)
  }
  return path
}

export const isNuxtRoute = (href: string): boolean => {
  const path = normalize(href.split(/[?#]/)[0] ?? '')
  return nuxtOwnedRoutes.some((route) => normalize(route) === path)
}
