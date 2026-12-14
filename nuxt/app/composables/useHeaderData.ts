import { validateContract } from '~/api/validate'
import { myHeaderResponseSchema, siteResponseSchema } from '~/api/generated/zod.gen'
import { MY_HEADER_KEY } from '~/utils/asyncKeys'
import { API_MY_HEADER_PATH, API_SITE_PATH, INTERNAL_SITE_PATH } from '~/utils/urls'

// Data that more than one component reads, so it is defined once and shares its useAsyncData key.
// Data that only one page or component reads is loaded in that file.

/** The server reads the global data from its shared cache. A browser that refetches uses the API. */
export const useSiteMenuAndFooter = () => {
  const { $fetchAnon } = useNuxtApp()
  return useAsyncData('composables/useHeaderData:site', async () => {
    if (import.meta.server) {
      return validateContract(siteResponseSchema, await $fetch<unknown>(INTERNAL_SITE_PATH), INTERNAL_SITE_PATH)
    }
    return await $fetchAnon(API_SITE_PATH, { schema: siteResponseSchema })
  }, { server: true })
}

/** Per-user header data. `isLoaded` is false during SSR and until the request settles. */
export const useSignedInHeader = () => {
  const { $fetchMy } = useNuxtApp()
  const { data, status, error } = useAsyncData(MY_HEADER_KEY, () => $fetchMy(API_MY_HEADER_PATH, { schema: myHeaderResponseSchema }), {
    server: false
  })
  logFailure(error, 'Could not load per-user header data')
  const isLoaded = computed(() => status.value === 'success' || status.value === 'error')
  return { data, isLoaded }
}
