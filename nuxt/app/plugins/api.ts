import type { z } from 'zod'
import { validateContract } from '~/api/validate'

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
// session cookies apply.
export default defineNuxtPlugin(() => {
  const { djangoOrigin } = useRuntimeConfig()

  const baseFetchAnon = $fetch.create({ baseURL: import.meta.server ? djangoOrigin : undefined })
  const baseFetchMy = $fetch.create({})

  return { provide: { fetchAnon: fetchAndValidate(baseFetchAnon), fetchMy: fetchAndValidate(baseFetchMy) } }
})
