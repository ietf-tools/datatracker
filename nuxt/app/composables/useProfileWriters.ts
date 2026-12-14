import type { z } from 'zod'
import {
  asciiSuggestionSchema,
  emailsResponseSchema,
  newEmailsResponseSchema,
  profileDetailsSchema,
  rolesResponseSchema
} from '~/api/generated/zod.gen'
import type { EmailsRequest, ProfileDetailsRequest, RolesRequest } from '~/types/api'
import { parseApiErrors, type ApiErrorItem } from '~/utils/apiErrors'
import type { WriteHttpMethod } from '~/utils/http'
import {
  API_PROFILE_ASCII_SUGGESTION_PATH,
  API_PROFILE_DETAILS_PATH,
  API_PROFILE_EMAILS_PATH,
  API_PROFILE_NEW_EMAIL_PATH,
  API_PROFILE_ROLES_PATH
} from '~/utils/urls'

export type SubmitResult<T> = { ok: true; data: T } | { ok: false; errors: ApiErrorItem[] }

/** Saves one section of the profile at a time, as the Django page does. Four components use it. */
export const useProfileWriters = () => {
  const { $fetchMy } = useNuxtApp()

  // $fetchMy adds the CSRF token to writes, and fails with the not-signed-in error when it has none.
  const writeProfileSection = async <Schema extends z.ZodType>(
    method: WriteHttpMethod,
    path: string,
    body: Record<string, unknown>,
    schema: Schema
  ): Promise<SubmitResult<z.output<Schema>>> => {
    try {
      return { ok: true, data: await $fetchMy(path, { method, body, schema }) }
    } catch (error) {
      return { ok: false, errors: parseApiErrors(error) }
    }
  }

  const saveDetails = (body: ProfileDetailsRequest) => writeProfileSection('PATCH', API_PROFILE_DETAILS_PATH, body, profileDetailsSchema)

  const saveEmails = (body: EmailsRequest) => writeProfileSection('PUT', API_PROFILE_EMAILS_PATH, body, emailsResponseSchema)

  const requestNewEmails = (addresses: string[]) =>
    writeProfileSection('POST', API_PROFILE_NEW_EMAIL_PATH, { addresses }, newEmailsResponseSchema)

  const saveRoles = (body: RolesRequest) => writeProfileSection('PUT', API_PROFILE_ROLES_PATH, body, rolesResponseSchema)

  const suggestAsciiName = async (name: string): Promise<SubmitResult<z.output<typeof asciiSuggestionSchema>>> => {
    try {
      return { ok: true, data: await $fetchMy(API_PROFILE_ASCII_SUGGESTION_PATH, { query: { name }, schema: asciiSuggestionSchema }) }
    } catch (error) {
      return { ok: false, errors: parseApiErrors(error) }
    }
  }

  return { saveDetails, saveEmails, requestNewEmails, saveRoles, suggestAsciiName }
}
