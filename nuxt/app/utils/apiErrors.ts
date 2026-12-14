import { ContractError } from '../api/validate'

/** One error from Django's standardized error response. `attr` is null for an error on no field. */
export type ApiErrorItem = { attr: string | null; code: string; detail: string }

/** The error for a write made without a session. */
export const NOT_SIGNED_IN: ApiErrorItem = {
  attr: null,
  code: 'not_signed_in',
  detail: 'You are not signed in. Reload the page and sign in again.'
}

/** The error for a response that does not match its schema. */
const UNEXPECTED_RESPONSE: ApiErrorItem = {
  attr: null,
  code: 'unexpected_response',
  detail: 'The server sent a response that this page does not understand. Reload the page and try again.'
}

const NETWORK_ERROR: ApiErrorItem = {
  attr: null,
  code: 'network_error',
  detail: 'Could not reach the server. Check your connection and try again.'
}

const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null

const parseApiErrorItem = (value: unknown): ApiErrorItem | null => {
  if (!isRecord(value) || typeof value.detail !== 'string') {
    return null
  }
  const attr = typeof value.attr === 'string' ? value.attr : null
  const code = typeof value.code === 'string' ? value.code : ''
  return { attr, code, detail: value.detail }
}

/**
 * Reads the errors from a failed request. The body of a fetch error holds Django's standardized
 * response, `{ type, errors: [{ code, detail, attr }] }`. Anything else becomes one general error.
 */
export const parseApiErrors = (error: unknown): ApiErrorItem[] => {
  if (error instanceof ContractError) {
    return [UNEXPECTED_RESPONSE]
  }
  const data = isRecord(error) ? error.data : undefined
  if (!isRecord(data) || !Array.isArray(data.errors)) {
    return [NETWORK_ERROR]
  }
  const items = data.errors.map(parseApiErrorItem).filter((item): item is ApiErrorItem => item !== null)
  if (!items.length) {
    return [NETWORK_ERROR]
  }
  return items
}

/** The messages for one field. */
export const listFieldErrorMessages = (items: ApiErrorItem[], attr: string): string[] =>
  items.filter((item) => item.attr === attr).map((item) => item.detail)

/** The messages that belong to no field of the form. */
export const listGeneralErrorMessages = (items: ApiErrorItem[], knownAttrs: string[]): string[] =>
  items.filter((item) => item.attr === null || !knownAttrs.some((attr) => item.attr === attr || item.attr?.startsWith(`${attr}.`))).map((item) => item.detail)

/**
 * The id of the form field that an error belongs to, or undefined when the form shows no such field.
 * An error on `addresses.1` belongs to the field `addresses`.
 */
export const findFieldId = (fieldIds: Record<string, string | undefined>, attr: string | null): string | undefined => {
  if (attr === null) {
    return undefined
  }
  return Object.entries(fieldIds).find(([name]) => attr === name || attr.startsWith(`${name}.`))?.[1]
}

export const hasErrorCode = (items: ApiErrorItem[], attr: string, code: string): boolean =>
  items.some((item) => item.attr === attr && item.code === code)
