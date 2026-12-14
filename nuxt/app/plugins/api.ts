import { isNil } from 'es-toolkit'
import type { z } from 'zod'
import { WRITE_HTTP_METHODS } from '~/utils/http'
import { myHeaderResponseSchema } from '~/api/generated/zod.gen'
import { validateContract } from '~/api/validate'
import { NOT_SIGNED_IN } from '~/utils/apiErrors'
import { MY_HEADER_KEY } from '~/utils/asyncKeys'

const WRITE_METHODS: ReadonlySet<string> = new Set(WRITE_HTTP_METHODS)

type FetchOptions = NonNullable<Parameters<typeof $fetch>[1]>

/**
 * Wraps a client so that every response is validated with the schema the caller names. A caller
 * cannot forget the validation, and gets the schema's type for the result.
 */
const fetchAndValidate =
  (client: typeof $fetch) =>
  async <Schema extends z.ZodType>(path: string, { schema, ...options }: FetchOptions & { schema: Schema }): Promise<z.output<Schema>> => {
    const data = await client<unknown>(path, options)
    return validateContract(schema, data, path)
  }

// Two clients. Both take the `schema` of the response and validate it. $fetchAnon is for anonymous data.
// On the server it calls Django directly and MUST NOT forward cookies, so the render is the same
// for every user. $fetchMy is for per-user data, which the browser fetches from the same origin, so
// session cookies apply. It sends the CSRF token that Django requires on every write. The token
// comes from the per-user header data.
export default defineNuxtPlugin(() => {
  const { djangoOrigin } = useRuntimeConfig()
  const { data: header } = useNuxtData<unknown>(MY_HEADER_KEY)

  const baseFetchAnon = $fetch.create({ baseURL: import.meta.server ? djangoOrigin : undefined })

  const baseFetchMy = $fetch.create({
    onRequest({ options }) {
      if (!WRITE_METHODS.has((options.method ?? 'GET').toUpperCase())) {
        return
      }
      // The header data is missing before it loads. Its sign_out is null for a person who is not signed in.
      const token = isNil(header.value) ? undefined : validateContract(myHeaderResponseSchema, header.value, MY_HEADER_KEY).sign_out?.csrf_token
      if (!token) {
        // Shaped like a failed response, so parseApiErrors reads it.
        throw Object.assign(new Error('Not signed in'), { data: { errors: [NOT_SIGNED_IN] } })
      }
      const headers = new Headers(options.headers)
      headers.set('X-CSRFToken', token)
      options.headers = headers
    }
  })

  return { provide: { fetchAnon: fetchAndValidate(baseFetchAnon), fetchMy: fetchAndValidate(baseFetchMy) } }
})
