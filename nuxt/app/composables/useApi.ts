import { zGroupMenuResponse, zHomeResponse, zMyHeaderResponse, zSiteResponse } from '~/api/generated/zod.gen'
import { validateContract } from '~/api/validate'
import { API_GROUP_MENU_PATH, API_HOME_PATH, API_MY_HEADER_PATH, API_SITE_PATH, INTERNAL_SITE_PATH } from '~/utils/urls'
import type { GroupMenuResponse, HomeResponse, MyHeaderResponse, SiteResponse } from '~/types/api'

// The server fetches anonymous data directly from Django and MUST NOT forward cookies, so the
// render is identical for all users. Per-user data is fetched client-side only. Responses are
// validated against the OpenAPI contract. Mismatches are logged, not thrown.
export const anonUrl = (path: string): string => {
  if (import.meta.server) {
    return `${useRuntimeConfig().apiBase}${path}`
  }
  return path
}

/** The server reads the global data from its shared cache. A browser that refetches uses the API. */
export const useSite = () =>
  useAsyncData('site', async () => {
    if (import.meta.server) {
      return await $fetch<SiteResponse>(INTERNAL_SITE_PATH)
    }
    const data = await $fetch<unknown>(API_SITE_PATH)
    return validateContract(zSiteResponse, data, API_SITE_PATH) as SiteResponse
  })

/** Choices for the home page search form. */
export const useHome = () =>
  useAsyncData('home', async () => {
    const path = API_HOME_PATH
    const data = await $fetch<unknown>(anonUrl(path))
    return validateContract(zHomeResponse, data, path) as HomeResponse
  })

/** Group lists. Fetched client-side on first menu open. */
export const useGroupMenu = () => {
  const data = useState<GroupMenuResponse | null>('group-menu', () => null)
  const load = async () => {
    if (!data.value) {
      const path = API_GROUP_MENU_PATH
      const response = await $fetch<unknown>(path)
      data.value = validateContract(zGroupMenuResponse, response, path) as GroupMenuResponse
    }
  }
  return { data, load }
}

/** Per-user header data. Client-only. `loaded` is false during SSR and until the request settles. */
export const useMyHeader = () => {
  const data = useState<MyHeaderResponse | null>('my-header', () => null)
  const loaded = useState('my-header-loaded', () => false)
  const load = async () => {
    try {
      const path = API_MY_HEADER_PATH
      const response = await $fetch<unknown>(path)
      data.value = validateContract(zMyHeaderResponse, response, path) as MyHeaderResponse
    } catch (error) {
      console.error('Could not load per-user header data', error)
    } finally {
      loaded.value = true
    }
  }
  return { data, loaded, load }
}
