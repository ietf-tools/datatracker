import { zGroupMenuResponse, zHomeResponse, zMyHeaderResponse, zSiteResponse } from '~/api/generated/zod.gen'
import { validateContract } from '~/api/validate'
import { MY_HEADER_KEY } from '~/utils/asyncKeys'
import { API_GROUP_MENU_PATH, API_HOME_PATH, API_MY_HEADER_PATH, API_SITE_PATH, INTERNAL_SITE_PATH } from '~/utils/urls'
import type { GroupMenuResponse, HomeResponse, MyHeaderResponse, SiteResponse } from '~/types/api'

// Anonymous data is fetched on the server, so the render is identical for all users. Per-user data
// is fetched in the browser only (`server: false`). Responses are validated against the OpenAPI
// contract. Mismatches are logged, not thrown. Requests go through $api and $mine (plugins/api.ts).

/** Logs a failed load. A failure does not stop the page. */
export const logFailure = (error: Ref<Error | undefined | null>, message: string) =>
  watch(error, (failure) => {
    if (failure) {
      console.error(message, failure)
    }
  })

/** The server reads the global data from its shared cache. A browser that refetches uses the API. */
export const useSite = () => {
  const { $api } = useNuxtApp()
  return useAsyncData('site', async () => {
    if (import.meta.server) {
      return await $fetch<SiteResponse>(INTERNAL_SITE_PATH)
    }
    const data = await $api<unknown>(API_SITE_PATH)
    return validateContract(zSiteResponse, data, API_SITE_PATH) as SiteResponse
  })
}

/** Choices for the home page search form. */
export const useHome = () => {
  const { $api } = useNuxtApp()
  return useAsyncData('home', () => $api<unknown>(API_HOME_PATH), {
    transform: (data) => validateContract(zHomeResponse, data, API_HOME_PATH) as HomeResponse
  })
}

/** Group lists. Fetched in the browser when the first component that uses them mounts. */
export const useGroupMenu = () => {
  const { $api } = useNuxtApp()
  const result = useAsyncData('group-menu', () => $api<unknown>(API_GROUP_MENU_PATH), {
    server: false,
    transform: (data) => validateContract(zGroupMenuResponse, data, API_GROUP_MENU_PATH) as GroupMenuResponse
  })
  logFailure(result.error, 'Could not load the group lists')
  return result
}

/** Per-user header data. `loaded` is false during SSR and until the request settles. */
export const useMyHeader = () => {
  const { $mine } = useNuxtApp()
  const { data, status, error } = useAsyncData(MY_HEADER_KEY, () => $mine<unknown>(API_MY_HEADER_PATH), {
    server: false,
    transform: (response) => validateContract(zMyHeaderResponse, response, API_MY_HEADER_PATH) as MyHeaderResponse
  })
  logFailure(error, 'Could not load per-user header data')
  const loaded = computed(() => status.value === 'success' || status.value === 'error')
  return { data, loaded }
}
