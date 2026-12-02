import process from 'node:process'
import tailwindcss from '@tailwindcss/vite'

// Same theme logic as Datatracker's theme.js (localStorage key "theme": auto | light | dark),
// run in <head> before first paint so there is no flash of the wrong theme.
const themeScript = `(()=>{try{var t=localStorage.getItem('theme')||'auto';if(t==='auto'){t=matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'}document.documentElement.setAttribute('data-theme',t)}catch(e){}})()`

// Where the dev server proxies Django requests (override with DJANGO_ORIGIN).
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
    // Dev only: mirror the Cloudflare Worker by sending /api/ to Django.
    devProxy: {
      '/api/': { target: `${django}/api/`, changeOrigin: true },
      '/doc/select2search/': { target: `${django}/doc/select2search/`, changeOrigin: true },
      '/status/latest.json': { target: `${django}/status/latest.json`, changeOrigin: true }
    }
  },
  runtimeConfig: {
    // Server-side base URL of Django, for anonymous server-rendered data (no cookies are forwarded).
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
