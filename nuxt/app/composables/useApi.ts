// Anonymous data is fetched on the server directly from Django with no cookies forwarded, so the
// render is identical for every user. Per-user data is fetched in the browser only.
export const anonUrl = (path: string): string => (import.meta.server ? `${useRuntimeConfig().apiBase}${path}` : path)

export const useSite = () =>
  useAsyncData('site', () => $fetch<import('~/types/api').SiteResponse>(anonUrl('/api/anon/_site.json')))

/** Group lists for the Groups menu: fetched in the browser the first time the menu is opened. */
export const useGroupMenu = () => {
  const data = useState<import('~/types/api').GroupMenuResponse | null>('group-menu', () => null)
  const load = async () => {
    if (!data.value) {
      data.value = await $fetch<import('~/types/api').GroupMenuResponse>('/api/anon/group-menu.json')
    }
  }
  return { data, load }
}

/** Per-user header data. Client only: `loaded` is false on the server and until the fetch returns. */
export const useMyHeader = () => {
  const data = useState<import('~/types/api').MyHeaderResponse | null>('my-header', () => null)
  const loaded = useState('my-header-loaded', () => false)
  const load = async () => {
    try {
      data.value = await $fetch<import('~/types/api').MyHeaderResponse>('/api/my/header.json')
    } catch (error) {
      console.error('Could not load per-user header data', error)
    } finally {
      loaded.value = true
    }
  }
  return { data, loaded, load }
}
