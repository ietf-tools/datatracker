/** One error from Django's standardized error response. `attr` is null for an error on no field. */
export type ApiErrorItem = { attr: string | null; code: string; detail: string }

/** The error for a write made without a session. */
export const NOT_SIGNED_IN: ApiErrorItem = {
  attr: null,
  code: 'not_signed_in',
  detail: 'You are not signed in. Reload the page and sign in again.'
}

const NETWORK_ERROR: ApiErrorItem = {
  attr: null,
  code: 'network_error',
  detail: 'Could not reach the server. Check your connection and try again.'
}

const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null

const toItem = (value: unknown): ApiErrorItem | null => {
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
  const data = isRecord(error) ? error.data : undefined
  if (!isRecord(data) || !Array.isArray(data.errors)) {
    return [NETWORK_ERROR]
  }
  const items = data.errors.map(toItem).filter((item): item is ApiErrorItem => item !== null)
  if (!items.length) {
    return [NETWORK_ERROR]
  }
  return items
}

/** The messages for one field. */
export const errorsFor = (items: ApiErrorItem[], attr: string): string[] =>
  items.filter((item) => item.attr === attr).map((item) => item.detail)

/** The messages that belong to no field of the form. */
export const generalErrors = (items: ApiErrorItem[], knownAttrs: string[]): string[] =>
  items.filter((item) => item.attr === null || !knownAttrs.some((attr) => item.attr === attr || item.attr?.startsWith(`${attr}.`))).map((item) => item.detail)

export const hasCode = (items: ApiErrorItem[], attr: string, code: string): boolean =>
  items.some((item) => item.attr === attr && item.code === code)
