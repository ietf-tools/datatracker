// Routes served by Nuxt. Links to any other route must be plain <a>, because Django serves it.
// Keep in sync with the Cloudflare Worker allowlist.
export const nuxtOwnedRoutes: readonly string[] = ['/', '/site-menu']

export const isNuxtRoute = (href: string): boolean => {
  const path = href.split(/[?#]/)[0] ?? ''
  return nuxtOwnedRoutes.includes(path)
}
