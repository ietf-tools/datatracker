const NUXT_DEV_PORT = 8001

// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: true },
  typescript: { strict: true },
  devServer: { port: NUXT_DEV_PORT }
})
