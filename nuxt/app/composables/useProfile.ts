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

const NOT_SIGNED_IN: ApiErrorItem = {
  attr: null,
  code: 'not_signed_in',
  detail: 'You are not signed in. Reload the page and sign in again.'
}

/** The signed-in user's profile. Client-only, because it is per-user. */
export const useProfile = () => {
  const profile = useState<ProfileResponse | null>('profile', () => null)
  const loadError = useState('profile-load-error', () => false)

  const load = async () => {
    loadError.value = false
    try {
      const data = await $fetch<unknown>(API_PROFILE_PATH)
      profile.value = validateContract(zProfileResponse, data, API_PROFILE_PATH) as ProfileResponse
    } catch (error) {
      console.error('Could not load the profile', error)
      loadError.value = true
    }
  }

  return { profile, loadError, load }
}

/** Saves one section of the profile at a time, as the Django page does. */
export const useProfileApi = () => {
  const { data: header } = useMyHeader()

  // Django enforces CSRF on every write. The token comes with the per-user header data.
  const write = async <T>(method: 'PATCH' | 'PUT' | 'POST', path: string, body: Record<string, unknown>, check: (data: unknown) => T): Promise<SubmitResult<T>> => {
    const token = header.value?.sign_out?.csrf_token
    if (!token) {
      return { ok: false, errors: [NOT_SIGNED_IN] }
    }
    try {
      const data = await $fetch<unknown>(path, { method, body, headers: { 'X-CSRFToken': token } })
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
      const data = await $fetch<unknown>(API_PROFILE_ASCII_SUGGESTION_PATH, { query: { name } })
      return { ok: true, data: validateContract(zAsciiSuggestion, data, API_PROFILE_ASCII_SUGGESTION_PATH) as AsciiSuggestion }
    } catch (error) {
      return { ok: false, errors: parseApiErrors(error) }
    }
  }

  return { saveDetails, saveEmails, requestNewEmails, saveRoles, suggestAscii }
}
