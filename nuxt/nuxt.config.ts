import process from 'node:process'
import tailwindcss from '@tailwindcss/vite'
import {
  API_PATH_PREFIX,
  APPLE_TOUCH_ICON_PATH,
  DJANGO_ORIGIN_DEFAULT,
  DOC_SEARCH_SUGGESTIONS_PATH,
  FAVICON_16_PATH,
  FAVICON_32_PATH,
  FONT_STYLESHEET_URLS,
  LEGACY_GROUP_MENU_PATH,
  MASK_ICON_PATH,
  SHARED_STATIC_PATH_PREFIX,
  STATIC_PATH_PREFIX,
  STATUS_LATEST_PATH,
  WEB_MANIFEST_PATH
} from './app/utils/urls'

// Same logic as Datatracker's theme.js (localStorage "theme": auto | light | dark). Runs in <head>
// before first paint to avoid briefly applying the wrong theme.
const themeScriptJs = `(()=>{try{var t=localStorage.getItem('theme')||'auto';if(t==='auto'){t=matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'}document.documentElement.setAttribute('data-theme',t)}catch(e){}})()`

// Dev proxy target for Django (override with DJANGO_ORIGIN).
const djangoOrigin = process.env.DJANGO_ORIGIN ?? DJANGO_ORIGIN_DEFAULT

const NUXT_DEV_PORT = 8001
// Expiry policy of the global anonymous data cache, in seconds.
const SITE_CACHE_MAX_AGE_SECONDS = 300
const SITE_CACHE_STALE_MAX_AGE_SECONDS = 3600

// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: true },
  css: ['~/assets/css/main.css'],
  components: [{ path: '~/components', pathPrefix: false }],
  vite: {
    plugins: [tailwindcss()]
  },
  typescript: {
    strict: true,
    // Type checks the build scripts, the design tokens and the e2e tests with the rest of the code.
    nodeTsConfig: { include: ['../design/**/*.ts', '../scripts/**/*.ts', '../e2e/**/*.ts'] }
  },
  devServer: { port: NUXT_DEV_PORT },
  nitro: {
    // Dev only. Proxies the API and the Django routes that the sign-in page uses, as the Cloudflare
    // Worker does in production.
    devProxy: {
      // Django rejects a POST whose Origin differs from its Host (CSRF), so the Origin is Django's.
      [API_PATH_PREFIX]: { target: `${djangoOrigin}${API_PATH_PREFIX}`, changeOrigin: true, headers: { Origin: djangoOrigin } },
      [DOC_SEARCH_SUGGESTIONS_PATH]: { target: `${djangoOrigin}${DOC_SEARCH_SUGGESTIONS_PATH}`, changeOrigin: true },
      [STATUS_LATEST_PATH]: { target: `${djangoOrigin}${STATUS_LATEST_PATH}`, changeOrigin: true },
      // Assets of the Django-rendered pages that the dev server serves, such as the sign-in page.
      // The /accounts/ routes are proxied by server/middleware/django-accounts.dev.ts.
      [LEGACY_GROUP_MENU_PATH]: { target: `${djangoOrigin}${LEGACY_GROUP_MENU_PATH}`, changeOrigin: true },
      [STATIC_PATH_PREFIX]: { target: `${djangoOrigin}${STATIC_PATH_PREFIX}`, changeOrigin: true },
      [SHARED_STATIC_PATH_PREFIX]: { target: `${djangoOrigin}${SHARED_STATIC_PATH_PREFIX}`, changeOrigin: true }
    }
  },
  runtimeConfig: {
    // Django origin for anonymous SSR data. Cookies MUST NOT be forwarded.
    djangoOrigin,
    // Expiry policy, in seconds, for the global anonymous data that the server caches in memory.
    // Within maxAgeSeconds it is reused. Up to staleMaxAgeSeconds it is served stale while refreshing.
    // Override with NUXT_SITE_CACHE_MAX_AGE_SECONDS and NUXT_SITE_CACHE_STALE_MAX_AGE_SECONDS.
    siteCache: { maxAgeSeconds: SITE_CACHE_MAX_AGE_SECONDS, staleMaxAgeSeconds: SITE_CACHE_STALE_MAX_AGE_SECONDS }
  },
  app: {
    head: {
      htmlAttrs: { lang: 'en' },
      meta: [
        { name: 'viewport', content: 'width=device-width, initial-scale=1' },
        { name: 'theme-color', content: '#ffffff' },
        { name: 'msapplication-TileColor', content: '#ffffff' }
      ],
      link: [
        ...FONT_STYLESHEET_URLS.map((href) => ({ rel: 'stylesheet' as const, href })),
        { rel: 'apple-touch-icon', sizes: '180x180', href: APPLE_TOUCH_ICON_PATH },
        { rel: 'icon', sizes: '32x32', href: FAVICON_32_PATH },
        { rel: 'icon', sizes: '16x16', href: FAVICON_16_PATH },
        { rel: 'manifest', href: WEB_MANIFEST_PATH },
        { rel: 'mask-icon', href: MASK_ICON_PATH, color: '#ffffff' }
      ],
      script: [{ key: 'theme', innerHTML: themeScriptJs, tagPosition: 'head' }]
    }
  }
})
