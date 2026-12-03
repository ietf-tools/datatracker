import {
  zAsciiSuggestion,
  zEmailsResponse,
  zNewEmailsResponse,
  zProfileDetails,
  zProfileResponse,
  zRolesResponse
} from '~/api/generated/zod.gen'
import { validateContract } from '~/api/validate'
import type {
  AsciiSuggestion,
  EmailsRequest,
  EmailsResponse,
  NewEmailsResponse,
  ProfileDetails,
  ProfileDetailsRequest,
  ProfileResponse,
  RolesRequest,
  RolesResponse
} from '~/types/api'
import { parseApiErrors, type ApiErrorItem } from '~/utils/apiErrors'
import {
  API_PROFILE_ASCII_SUGGESTION_PATH,
  API_PROFILE_DETAILS_PATH,
  API_PROFILE_EMAILS_PATH,
  API_PROFILE_NEW_EMAIL_PATH,
  API_PROFILE_PATH,
  API_PROFILE_ROLES_PATH
} from '~/utils/urls'

export type SubmitResult<T> = { ok: true; data: T } | { ok: false; errors: ApiErrorItem[] }

/** The signed-in user's profile. Fetched in the browser only, because it is per-user. */
export const useProfile = () => {
  const { $mine } = useNuxtApp()
  const { data, error } = useAsyncData('profile', () => $mine<unknown>(API_PROFILE_PATH), {
    server: false,
    transform: (response) => validateContract(zProfileResponse, response, API_PROFILE_PATH) as ProfileResponse
  })
  logFailure(error, 'Could not load the profile')
  return { profile: data, loadError: computed(() => Boolean(error.value)) }
}

/** Saves one section of the profile at a time, as the Django page does. */
export const useProfileApi = () => {
  const { $mine } = useNuxtApp()

  // $mine adds the CSRF token to writes, and fails with the not-signed-in error when it has none.
  const write = async <T>(method: 'PATCH' | 'PUT' | 'POST', path: string, body: Record<string, unknown>, check: (data: unknown) => T): Promise<SubmitResult<T>> => {
    try {
      const data = await $mine<unknown>(path, { method, body })
      return { ok: true, data: check(data) }
    } catch (error) {
      return { ok: false, errors: parseApiErrors(error) }
    }
  }

  const saveDetails = (body: ProfileDetailsRequest) =>
    write('PATCH', API_PROFILE_DETAILS_PATH, body, (data) => validateContract(zProfileDetails, data, API_PROFILE_DETAILS_PATH) as ProfileDetails)

  const saveEmails = (body: EmailsRequest) =>
    write('PUT', API_PROFILE_EMAILS_PATH, body, (data) => validateContract(zEmailsResponse, data, API_PROFILE_EMAILS_PATH) as EmailsResponse)

  const requestNewEmails = (addresses: string[]) =>
    write('POST', API_PROFILE_NEW_EMAIL_PATH, { addresses }, (data) => validateContract(zNewEmailsResponse, data, API_PROFILE_NEW_EMAIL_PATH) as NewEmailsResponse)

  const saveRoles = (body: RolesRequest) =>
    write('PUT', API_PROFILE_ROLES_PATH, body, (data) => validateContract(zRolesResponse, data, API_PROFILE_ROLES_PATH) as RolesResponse)

  const suggestAscii = async (name: string): Promise<SubmitResult<AsciiSuggestion>> => {
    try {
      const data = await $mine<unknown>(API_PROFILE_ASCII_SUGGESTION_PATH, { query: { name } })
      return { ok: true, data: validateContract(zAsciiSuggestion, data, API_PROFILE_ASCII_SUGGESTION_PATH) as AsciiSuggestion }
    } catch (error) {
      return { ok: false, errors: parseApiErrors(error) }
    }
  }

  return { saveDetails, saveEmails, requestNewEmails, saveRoles, suggestAscii }
}
