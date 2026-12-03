import type { Page, Route } from '@playwright/test'
import myAd from '../../fixtures/my-header.ad.json' with { type: 'json' }
import myAnonymous from '../../fixtures/my-header.anonymous.json' with { type: 'json' }
import profileFixture from '../../fixtures/profile.json' with { type: 'json' }
import {
  API_MY_HEADER_PATH,
  API_PROFILE_ASCII_SUGGESTION_PATH,
  API_PROFILE_DETAILS_PATH,
  API_PROFILE_EMAILS_PATH,
  API_PROFILE_NEW_EMAIL_PATH,
  API_PROFILE_PATH,
  API_PROFILE_ROLES_PATH
} from '../../app/utils/urls'

type Json = Record<string, any>

export type MockProfile = {
  /** The JSON bodies of the writes the page sent, by path. */
  writes: { method: string; path: string; body: Json; csrf: string | undefined }[]
  /** Makes the next write to this path fail with these standardized errors. */
  failNext: (path: string, errors: { code: string; detail: string; attr: string | null }[]) => void
}

const json = (route: Route, status: number, body: unknown) =>
  route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })

/**
 * Stands in for the profile API with state, so a saved change shows in the next read. The tests do
 * not need Django. The real API's rules are tested in Django.
 */
export const mockProfile = async (page: Page, options: { signedIn?: boolean } = {}): Promise<MockProfile> => {
  const state: Json = structuredClone(profileFixture)
  const failures = new Map<string, { code: string; detail: string; attr: string | null }[]>()
  const mock: MockProfile = {
    writes: [],
    failNext: (path, errors) => failures.set(path, errors)
  }

  await page.route(`**${API_MY_HEADER_PATH}`, (route) => json(route, 200, options.signedIn === false ? myAnonymous : myAd))
  await page.route(`**${API_PROFILE_PATH.replace(/\.json$/, '')}**`, async (route) => {
    const request = route.request()
    const method = request.method()
    const path = new URL(request.url()).pathname
    if (method === 'GET' && path === API_PROFILE_PATH) {
      return json(route, 200, state)
    }
    if (method === 'GET' && path === API_PROFILE_ASCII_SUGGESTION_PATH) {
      return json(route, 200, { ascii: 'Latin Name', differs: true })
    }
    const body = request.postDataJSON() as Json
    mock.writes.push({ method, path, body, csrf: request.headers()['x-csrftoken'] })
    const errors = failures.get(path)
    if (errors) {
      failures.delete(path)
      return json(route, 400, { type: 'validation_error', errors })
    }
    if (path === API_PROFILE_DETAILS_PATH) {
      state.person = { ...state.person, ...body }
      return json(route, 200, state.person)
    }
    if (path === API_PROFILE_EMAILS_PATH) {
      for (const email of state.emails) {
        email.primary = email.address === body.primary_email
        email.active = body.active_emails.includes(email.address)
      }
      return json(route, 200, { emails: state.emails })
    }
    if (path === API_PROFILE_NEW_EMAIL_PATH) {
      return json(route, 202, { requested: body.addresses })
    }
    if (path === API_PROFILE_ROLES_PATH) {
      for (const assignment of body.roles) {
        const role = state.roles.find((candidate: Json) => candidate.id === assignment.id)
        if (role) role.email = assignment.email
      }
      return json(route, 200, { roles: state.roles })
    }
    return route.fallback()
  })
  return mock
}
