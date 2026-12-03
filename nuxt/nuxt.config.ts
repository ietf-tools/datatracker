import process from 'node:process'
import tailwindcss from '@tailwindcss/vite'
import {
  ACCOUNTS_PREFIX,
  API_PREFIX,
  APPLE_TOUCH_ICON_SRC,
  DJANGO_ORIGIN_DEFAULT,
  DOC_SEARCH_SUGGESTIONS_PATH,
  FAVICON_16_SRC,
  FAVICON_32_SRC,
  FONT_STYLESHEET_URLS,
  LEGACY_GROUP_MENU_PATH,
  MASK_ICON_SRC,
  SHARED_STATIC_PREFIX,
  STATIC_PREFIX,
  STATUS_LATEST_PATH,
  WEB_MANIFEST_PATH
} from './app/utils/urls'

// Same logic as Datatracker's theme.js (localStorage "theme": auto | light | dark). Runs in <head>
// before first paint to avoid briefly applying the wrong theme.
const themeScript = `(()=>{try{var t=localStorage.getItem('theme')||'auto';if(t==='auto'){t=matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'}document.documentElement.setAttribute('data-theme',t)}catch(e){}})()`

// Dev proxy target for Django (override with DJANGO_ORIGIN).
const django = process.env.DJANGO_ORIGIN ?? DJANGO_ORIGIN_DEFAULT

// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: true },
  css: ['~/assets/css/main.css'],
  components: [{ path: '~/components', pathPrefix: false }],
  vite: {
    plugins: [tailwindcss()]
  },
  typescript: { strict: true },
  devServer: { port: 8001 },
  nitro: {
    // Dev only. Proxies the API and the Django routes that the sign-in page uses, as the Cloudflare
    // Worker does in production.
    devProxy: {
      [API_PREFIX]: { target: `${django}${API_PREFIX}`, changeOrigin: true },
      [DOC_SEARCH_SUGGESTIONS_PATH]: { target: `${django}${DOC_SEARCH_SUGGESTIONS_PATH}`, changeOrigin: true },
      [STATUS_LATEST_PATH]: { target: `${django}${STATUS_LATEST_PATH}`, changeOrigin: true },
      // Django-rendered sign-in pages and their assets. Django rejects a POST whose Origin differs
      // from its Host (CSRF), so the Origin is rewritten to Django's. autoRewrite points redirects
      // back at the Nuxt origin.
      [ACCOUNTS_PREFIX]: { target: `${django}${ACCOUNTS_PREFIX}`, changeOrigin: true, autoRewrite: true, headers: { Origin: django } },
      [LEGACY_GROUP_MENU_PATH]: { target: `${django}${LEGACY_GROUP_MENU_PATH}`, changeOrigin: true },
      [STATIC_PREFIX]: { target: `${django}${STATIC_PREFIX}`, changeOrigin: true },
      [SHARED_STATIC_PREFIX]: { target: `${django}${SHARED_STATIC_PREFIX}`, changeOrigin: true }
    }
  },
  runtimeConfig: {
    // Django base URL for anonymous SSR data. Cookies MUST NOT be forwarded.
    apiBase: django,
    // Expiry policy, in seconds, for the global anonymous data that the server caches in memory.
    // Within maxAge it is reused. Up to staleMaxAge it is served stale while refreshing.
    // Override with NUXT_SITE_CACHE_MAX_AGE and NUXT_SITE_CACHE_STALE_MAX_AGE.
    siteCache: { maxAge: 300, staleMaxAge: 3600 }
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
        { rel: 'apple-touch-icon', sizes: '180x180', href: APPLE_TOUCH_ICON_SRC },
        { rel: 'icon', sizes: '32x32', href: FAVICON_32_SRC },
        { rel: 'icon', sizes: '16x16', href: FAVICON_16_SRC },
        { rel: 'manifest', href: WEB_MANIFEST_PATH },
        { rel: 'mask-icon', href: MASK_ICON_SRC, color: '#ffffff' }
      ],
      script: [{ key: 'theme', innerHTML: themeScript, tagPosition: 'head' }]
    }
  }
})
