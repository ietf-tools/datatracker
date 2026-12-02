// Routes served by Nuxt. Everything else is served by Django and must be linked with a plain <a>,
// because client-side navigation to a Django route would not work. Keep in step with the
// Cloudflare Worker allowlist.
export const nuxtOwnedRoutes: readonly string[] = ['/', '/site-menu']

export const isNuxtRoute = (href: string): boolean => {
  const path = href.split(/[?#]/)[0] ?? ''
  return nuxtOwnedRoutes.includes(path)
}
