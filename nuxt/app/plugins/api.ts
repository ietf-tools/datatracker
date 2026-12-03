import { NOT_SIGNED_IN } from '~/utils/apiErrors'
import { MY_HEADER_KEY } from '~/utils/asyncKeys'
import type { MyHeaderResponse } from '~/types/api'

const WRITE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

// Two $fetch clients. $api is for anonymous data. On the server it calls Django directly and
// MUST NOT forward cookies, so the render is the same for every user. $mine is for per-user data,
// which the browser fetches from the same origin, so session cookies apply. It sends the CSRF
// token that Django requires on every write. The token comes from the per-user header data.
export default defineNuxtPlugin(() => {
  const { apiBase } = useRuntimeConfig()
  const { data: header } = useNuxtData<MyHeaderResponse>(MY_HEADER_KEY)

  const api = $fetch.create({ baseURL: import.meta.server ? apiBase : undefined })

  const mine = $fetch.create({
    onRequest({ options }) {
      if (!WRITE_METHODS.has((options.method ?? 'GET').toUpperCase())) {
        return
      }
      const token = header.value?.sign_out?.csrf_token
      if (!token) {
        // Shaped like a failed response, so parseApiErrors reads it.
        throw Object.assign(new Error('Not signed in'), { data: { errors: [NOT_SIGNED_IN] } })
      }
      const headers = new Headers(options.headers)
      headers.set('X-CSRFToken', token)
      options.headers = headers
    }
  })

  return { provide: { api, mine } }
})
