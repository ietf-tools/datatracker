import { HOME_PATH, SITE_MENU_PATH } from './urls'

// Routes served by Nuxt. Links to any other route MUST be plain <a>, because Django serves it.
// This list MUST stay in sync with the Cloudflare Worker allowlist.
export const nuxtOwnedRoutes: readonly string[] = [HOME_PATH, SITE_MENU_PATH]

export const isNuxtRoute = (href: string): boolean => {
  const path = href.split(/[?#]/)[0] ?? ''
  return nuxtOwnedRoutes.includes(path)
}
