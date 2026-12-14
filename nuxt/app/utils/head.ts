/** The name of the site, which ends the title of every page that has its own title. */
const SITE_NAME = 'Datatracker'

/** The title of a page that has none of its own, which is the home page. */
const DEFAULT_TITLE = 'IETF Datatracker'

/** The title of a page, such as `Your account - Datatracker`. */
export const buildPageTitle = (title: string | undefined): string => (title ? `${title} - ${SITE_NAME}` : DEFAULT_TITLE)

/**
 * The head of a page that search engines may index MUST describe it. A page that is not indexed,
 * such as one that shows data of a signed-in person, needs no description.
 */
export type PageHeadOptions =
  | { noindex: true; title?: MaybeRefOrGetter<string | undefined>; description?: string }
  | { noindex?: false; title?: MaybeRefOrGetter<string | undefined>; description: string }

/**
 * Sets the title and the meta tags that vary per page. Every page and layout calls it, and none sets a
 * title or `robots` itself. Tags that are the same on every page are in `app.head` in nuxt.config.ts.
 */
export const usePageHead = (options: PageHeadOptions) => {
  useHead({
    title: () => buildPageTitle(toValue(options.title)),
    meta: [
      ...(options.description ? [{ name: 'description', content: options.description }] : []),
      ...(options.noindex ? [{ name: 'robots', content: 'noindex' }] : [])
    ]
  })
}
