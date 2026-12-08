import { myHeaderResponseSchema, siteResponseSchema } from '~/api/generated/zod.gen'
import { MY_HEADER_KEY } from '~/utils/asyncKeys'
import { API_MY_HEADER_PATH, API_SITE_PATH } from '~/utils/urls'

// Data that more than one component reads, so it is defined once and shares its useAsyncData key.
// Data that only one page or component reads is loaded in that file.

/** The menu data that is the same for every visitor. */
export const useSiteMenuAndFooter = () => {
  const { $fetchAnon } = useNuxtApp()
  return useAsyncData('composables/useHeaderData:site', () => $fetchAnon(API_SITE_PATH, { schema: siteResponseSchema }), { server: true })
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
