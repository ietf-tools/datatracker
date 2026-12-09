import { describe, expect, test } from 'vitest'
import { buildPageTitle } from './head'

describe('buildPageTitle', () => {
  test('ends the title of a page with the site name', () => {
    expect(buildPageTitle('Your account')).toBe('Your account - Datatracker')
  })

  test('uses the default title for a page without one', () => {
    expect(buildPageTitle(undefined)).toBe('IETF Datatracker')
    expect(buildPageTitle('')).toBe('IETF Datatracker')
  })
})
