import { globSync } from 'node:fs'
import { describe, expect, test } from 'vitest'
import { nuxtOwnedRoutes } from './routes'

// nuxtOwnedRoutes decides which links are client-side and which routes the dev proxy leaves to
// Nuxt. It MUST list exactly the routes of app/pages, or a link to a Nuxt page would reload the
// page, or a Django page would be treated as Nuxt's.
const routeOf = (file: string): string => {
  if (file.includes('[')) {
    throw new Error(`${file}: dynamic routes need an explicit entry in this test`)
  }
  const path = `/${file.replace(/\.vue$/, '')}`.replace(/\/index$/, '')
  return path === '' ? '/' : path
}
const normalize = (path: string): string => (path.length > 1 ? path.replace(/\/$/, '') : path)

describe('nuxtOwnedRoutes', () => {
  test('matches the page files', () => {
    const files = globSync('**/*.vue', { cwd: new URL('../pages', import.meta.url) })
    expect(files.map(routeOf).sort()).toEqual(nuxtOwnedRoutes.map(normalize).sort())
  })
})
