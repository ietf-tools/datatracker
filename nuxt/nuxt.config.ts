import tailwindcss from '@tailwindcss/vite'

// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: true },
  css: ['~/assets/css/main.css'],
  vite: {
    plugins: [tailwindcss()]
  },
  typescript: { strict: true },
  devServer: { port: 8001 },
  nitro: {
    // Dev only: mirror the Cloudflare Worker by sending /api/ to Django.
    devProxy: {
      '/api/': { target: 'http://localhost:8000/api/', changeOrigin: true }
    }
  }
})
