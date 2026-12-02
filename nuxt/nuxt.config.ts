import process from 'node:process'
import tailwindcss from '@tailwindcss/vite'

// Same logic as Datatracker's theme.js (localStorage "theme": auto | light | dark). Runs in <head>
// before first paint to avoid a theme flash.
const themeScript = `(()=>{try{var t=localStorage.getItem('theme')||'auto';if(t==='auto'){t=matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'}document.documentElement.setAttribute('data-theme',t)}catch(e){}})()`

// Dev proxy target for Django (override with DJANGO_ORIGIN).
const django = process.env.DJANGO_ORIGIN ?? 'http://localhost:8000'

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
    // Dev only. Proxies /api/ to Django, as the Cloudflare Worker does in production.
    devProxy: {
      '/api/': { target: `${django}/api/`, changeOrigin: true },
      '/doc/select2search/': { target: `${django}/doc/select2search/`, changeOrigin: true },
      '/status/latest.json': { target: `${django}/status/latest.json`, changeOrigin: true },
      // Django-rendered sign-in pages and their assets. Django rejects a POST whose Origin differs
      // from its Host (CSRF), so the Origin is rewritten to Django's. autoRewrite points redirects
      // back at the Nuxt origin.
      '/accounts/': { target: `${django}/accounts/`, changeOrigin: true, autoRewrite: true, headers: { Origin: django } },
      '/group/groupmenu.json': { target: `${django}/group/groupmenu.json`, changeOrigin: true },
      '/static/': { target: `${django}/static/`, changeOrigin: true },
      '/_static/': { target: `${django}/_static/`, changeOrigin: true }
    }
  },
  runtimeConfig: {
    // Django base URL for anonymous SSR data. Cookies MUST NOT be forwarded.
    apiBase: django
  },
  app: {
    head: {
      htmlAttrs: { lang: 'en' },
      meta: [{ name: 'viewport', content: 'width=device-width, initial-scale=1' }],
      link: [
        { rel: 'stylesheet', href: 'https://static.ietf.org/fonts/inter/import.css' },
        { rel: 'stylesheet', href: 'https://static.ietf.org/fonts/noto-sans-mono/import.css' }
      ],
      script: [{ key: 'theme', innerHTML: themeScript, tagPosition: 'head' }]
    }
  }
})
