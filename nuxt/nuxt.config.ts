import tailwindcss from '@tailwindcss/vite'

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
  devServer: { port: NUXT_DEV_PORT }
})
