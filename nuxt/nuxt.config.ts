import process from 'node:process'
import tailwindcss from '@tailwindcss/vite'
import { API_PATH_PREFIX, DJANGO_ORIGIN_DEFAULT } from './app/utils/urls'

// Dev proxy target for Django (override with DJANGO_ORIGIN).
const djangoOrigin = process.env.DJANGO_ORIGIN ?? DJANGO_ORIGIN_DEFAULT

const NUXT_DEV_PORT = 8001

// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: true },
  css: ['~/assets/css/main.css'],
  vite: {
    plugins: [tailwindcss()]
  },
  typescript: {
    strict: true,
    // Type checks the build scripts and the design tokens with the rest of the code.
    nodeTsConfig: { include: ['../design/**/*.ts', '../scripts/**/*.ts'] }
  },
  devServer: { port: NUXT_DEV_PORT },
  nitro: {
    // Dev only. Proxies the API, as the Cloudflare Worker does in production.
    devProxy: {
      // Django rejects a POST whose Origin differs from its Host (CSRF), so the Origin is Django's.
      [API_PATH_PREFIX]: { target: `${djangoOrigin}${API_PATH_PREFIX}`, changeOrigin: true, headers: { Origin: djangoOrigin } }
    }
  },
  runtimeConfig: {
    // Django origin for anonymous SSR data. Cookies MUST NOT be forwarded.
    djangoOrigin
  }
})
