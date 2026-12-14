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
import { HTTP_STATUS } from '../../app/utils/http'
import {
  emailsChangeRequestSchema,
  newEmailsChangeRequestSchema,
  patchedProfileDetailsChangeRequestSchema,
  profileResponseSchema,
  rolesChangeRequestSchema
} from '../../app/api/generated/zod.gen'

export type MockProfile = {
  /** The JSON bodies of the writes the page sent, by path. */
  writes: { method: string; path: string; body: unknown; csrf: string | undefined }[]
  /** Makes the next write to this path fail with these standardized errors. */
  failNext: (path: string, errors: { code: string; detail: string; attr: string | null }[]) => void
}

/** The extension of a JSON endpoint path. */
const JSON_EXTENSION_PATTERN = /\.json$/

const fulfillWithJson = (route: Route, status: number, body: unknown) =>
  route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })

/**
 * Stands in for the profile API with state, so a saved change shows in the next read. The tests do
 * not need Django. The real API's rules are tested in Django.
 */
export const mockProfile = async (page: Page, options: { signedIn?: boolean } = {}): Promise<MockProfile> => {
  const state = profileResponseSchema.parse(profileFixture)
  const failures = new Map<string, { code: string; detail: string; attr: string | null }[]>()
  const mock: MockProfile = {
    writes: [],
    failNext: (path, errors) => failures.set(path, errors)
  }

  await page.route(`**${API_MY_HEADER_PATH}`, (route) => fulfillWithJson(route, HTTP_STATUS.ok, options.signedIn === false ? myAnonymous : myAd))
  await page.route(`**${API_PROFILE_PATH.replace(JSON_EXTENSION_PATTERN, '')}**`, async (route) => {
    const request = route.request()
    const method = request.method()
    const path = new URL(request.url()).pathname
    if (method === 'GET' && path === API_PROFILE_PATH) {
      return fulfillWithJson(route, HTTP_STATUS.ok, state)
    }
    if (method === 'GET' && path === API_PROFILE_ASCII_SUGGESTION_PATH) {
      return fulfillWithJson(route, HTTP_STATUS.ok, { ascii: 'Latin Name', differs_from_name: true })
    }
    const body: unknown = request.postDataJSON()
    mock.writes.push({ method, path, body, csrf: request.headers()['x-csrftoken'] })
    const errors = failures.get(path)
    if (errors) {
      failures.delete(path)
      return fulfillWithJson(route, HTTP_STATUS.badRequest, { type: 'validation_error', errors })
    }
    if (path === API_PROFILE_DETAILS_PATH) {
      state.person = { ...state.person, ...patchedProfileDetailsChangeRequestSchema.parse(body) }
      return fulfillWithJson(route, HTTP_STATUS.ok, state.person)
    }
    if (path === API_PROFILE_EMAILS_PATH) {
      const change = emailsChangeRequestSchema.parse(body)
      for (const email of state.emails) {
        email.primary = email.address === change.primary_email_address
        email.active = email.address !== undefined && change.active_email_addresses.includes(email.address)
      }
      return fulfillWithJson(route, HTTP_STATUS.ok, { emails: state.emails })
    }
    if (path === API_PROFILE_NEW_EMAIL_PATH) {
      return fulfillWithJson(route, HTTP_STATUS.accepted, { requested: newEmailsChangeRequestSchema.parse(body).addresses })
    }
    if (path === API_PROFILE_ROLES_PATH) {
      for (const assignment of rolesChangeRequestSchema.parse(body).roles) {
        const role = state.roles.find((candidate) => candidate.id === assignment.id)
        if (!role) {
          continue
        }
        role.email_address = assignment.email_address
      }
      return fulfillWithJson(route, HTTP_STATUS.ok, { roles: state.roles })
    }
    return route.fallback()
  })
  return mock
}
