import { HOME_PATH, PROFILE_PATH, SITE_MENU_PATH } from './urls'

// Routes served by Nuxt. Links to any other route MUST be plain <a>, because Django serves it.
// This list MUST stay in sync with the Cloudflare Worker allowlist.
export const nuxtOwnedPaths: readonly string[] = [HOME_PATH, SITE_MENU_PATH, PROFILE_PATH]

/** The character that starts the query or the fragment of an href. */
const QUERY_OR_FRAGMENT_START_PATTERN = /[?#]/

/** A route matches with or without a trailing slash, as in the router. */
const stripTrailingSlash = (path: string): string => {
  if (path.length > 1 && path.endsWith('/')) {
    return path.slice(0, -1)
  }
  return path
}

export const isNuxtOwnedHref = (href: string): boolean => {
  const path = stripTrailingSlash(href.split(QUERY_OR_FRAGMENT_START_PATTERN)[0] ?? '')
  return nuxtOwnedPaths.some((route) => stripTrailingSlash(route) === path)
}
