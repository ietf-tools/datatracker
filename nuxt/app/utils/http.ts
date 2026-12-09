/** HTTP status codes used by the app, the mock servers and the tests. */
export const HTTP_STATUS = {
  ok: 200,
  accepted: 202,
  noContent: 204,
  badRequest: 400,
  notFound: 404,
  serverErrorMin: 500
} as const

/** The methods that change data, so the request needs the CSRF token. */
export const WRITE_HTTP_METHODS = ['POST', 'PUT', 'PATCH', 'DELETE'] as const
export type WriteHttpMethod = (typeof WRITE_HTTP_METHODS)[number]
