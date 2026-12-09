import { globSync } from 'node:fs'
import { describe, expect, test } from 'vitest'
import { nuxtOwnedPaths } from './routes'

/** The extension of a page file. */
const VUE_EXTENSION_PATTERN = /\.vue$/
/** The `index` page of a directory, which is the route of the directory itself. */
const INDEX_SEGMENT_PATTERN = /\/index$/
/** A slash at the end of a path. */
const TRAILING_SLASH_PATTERN = /\/$/

// nuxtOwnedPaths decides which links are client-side and which routes the dev proxy leaves to
// Nuxt. It MUST list exactly the routes of app/pages, or a link to a Nuxt page would reload the
// page, or a Django page would be treated as Nuxt's.
const deriveRouteFromPageFile = (file: string): string => {
  if (file.includes('[')) {
    throw new Error(`${file}: dynamic routes need an explicit entry in this test`)
  }
  const path = `/${file.replace(VUE_EXTENSION_PATTERN, '')}`.replace(INDEX_SEGMENT_PATTERN, '')
  return path === '' ? '/' : path
}
const stripTrailingSlash = (path: string): string => (path.length > 1 ? path.replace(TRAILING_SLASH_PATTERN, '') : path)

describe('nuxtOwnedPaths', () => {
  test('matches the page files', () => {
    const files = globSync('**/*.vue', { cwd: new URL('../pages', import.meta.url) })
    expect(files.map(deriveRouteFromPageFile).sort()).toEqual(nuxtOwnedPaths.map(stripTrailingSlash).sort())
  })
})
