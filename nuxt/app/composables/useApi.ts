import { zGroupMenuResponse, zHomeResponse, zMyHeaderResponse, zSiteResponse } from '~/api/generated/zod.gen'
import { validateContract } from '~/api/validate'
import type { GroupMenuResponse, HomeResponse, MyHeaderResponse, SiteResponse } from '~/types/api'

// The server fetches anonymous data directly from Django and MUST NOT forward cookies, so the
// render is identical for all users. Per-user data is fetched client-side only. Responses are
// validated against the OpenAPI contract. Mismatches are logged, not thrown.
export const anonUrl = (path: string): string => (import.meta.server ? `${useRuntimeConfig().apiBase}${path}` : path)

export const useSite = () =>
  useAsyncData('site', async () => {
    const path = '/api/anon/v1/_site.json'
    return validateContract(zSiteResponse, await $fetch<unknown>(anonUrl(path)), path) as SiteResponse
  })

/** Choices for the home page search form. */
export const useHome = () =>
  useAsyncData('home', async () => {
    const path = '/api/anon/v1/home.json'
    return validateContract(zHomeResponse, await $fetch<unknown>(anonUrl(path)), path) as HomeResponse
  })

/** Group lists. Fetched client-side on first menu open. */
export const useGroupMenu = () => {
  const data = useState<GroupMenuResponse | null>('group-menu', () => null)
  const load = async () => {
    if (!data.value) {
      const path = '/api/anon/v1/group-menu.json'
      data.value = validateContract(zGroupMenuResponse, await $fetch<unknown>(path), path) as GroupMenuResponse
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
      const path = '/api/my/v1/header.json'
      data.value = validateContract(zMyHeaderResponse, await $fetch<unknown>(path), path) as MyHeaderResponse
    } catch (error) {
      console.error('Could not load per-user header data', error)
    } finally {
      loaded.value = true
    }
  }
  return { data, loaded, load }
}
