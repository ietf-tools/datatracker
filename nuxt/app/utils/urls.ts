// Paths and URLs used by the app. Django-owned routes are linked with plain anchors (see routes.ts).

// Nuxt routes
export const HOME_PATH = '/'
export const SITE_MENU_PATH = '/site-menu'

// Django routes
export const ACCOUNTS_PATH_PREFIX = '/accounts/'
export const LOGIN_PATH = `${ACCOUNTS_PATH_PREFIX}login/` as const
export const PROFILE_PATH = `${ACCOUNTS_PATH_PREFIX}profile/` as const
export const ABOUT_PATH = '/release/about'
export const DOC_SEARCH_PATH = '/doc/search/'
export const DOC_SEARCH_SUGGESTIONS_PATH = '/doc/select2search/document/all/'
export const STATUS_LATEST_PATH = '/status/latest.json'
// Requested by the Django-rendered sign-in page, so the dev server proxies it.
export const LEGACY_GROUP_MENU_PATH = '/group/groupmenu.json'

// Django assets
export const STATIC_PATH_PREFIX = '/static/'
export const SHARED_STATIC_PATH_PREFIX = '/_static/'

// Django APIs. The OpenAPI schema (openapi/schema.json) describes them.
export const API_PATH_PREFIX = '/api/'
// Nuxt server route that serves the cached global anonymous data to server-side rendering
export const INTERNAL_SITE_PATH = '/_internal/site.json'
export const API_SITE_PATH = `${API_PATH_PREFIX}anon/v1/_site.json` as const
export const API_GROUP_MENU_PATH = `${API_PATH_PREFIX}anon/v1/group-menu.json` as const
export const API_HOME_PATH = `${API_PATH_PREFIX}anon/v1/home.json` as const
export const API_MY_HEADER_PATH = `${API_PATH_PREFIX}my/v1/header.json` as const
export const API_PROFILE_PATH = `${API_PATH_PREFIX}my/v1/accounts/profile.json` as const
export const API_PROFILE_DETAILS_PATH = `${API_PATH_PREFIX}my/v1/accounts/profile/details/` as const
export const API_PROFILE_ASCII_SUGGESTION_PATH = `${API_PATH_PREFIX}my/v1/accounts/profile/ascii-suggestion/` as const
export const API_PROFILE_EMAILS_PATH = `${API_PATH_PREFIX}my/v1/accounts/profile/emails/` as const
export const API_PROFILE_NEW_EMAIL_PATH = `${API_PATH_PREFIX}my/v1/accounts/profile/new-email/` as const
export const API_PROFILE_ROLES_PATH = `${API_PATH_PREFIX}my/v1/accounts/profile/roles/` as const

// Images served from public/
export const IETF_LOGO_PATH = '/ietf-logo.svg'
export const IETF_LOGO_WHITE_PATH = '/ietf-logo-white.svg'
export const IETF_LOGO_NOR_PATH = '/ietf-logo-nor.svg'
export const IETF_LOGO_NOR_WHITE_PATH = '/ietf-logo-nor-white.svg'

// Icons and manifest served from public/
export const APPLE_TOUCH_ICON_PATH = '/ietf-logo-nor-180.png'
export const FAVICON_32_PATH = '/ietf-logo-nor-32.png'
export const FAVICON_16_PATH = '/ietf-logo-nor-16.png'
export const MASK_ICON_PATH = '/ietf-logo-nor-mask.svg'
export const WEB_MANIFEST_PATH = '/site.webmanifest'

// Django origin used by the dev proxy and the e2e tests when DJANGO_ORIGIN is not set
export const DJANGO_ORIGIN_DEFAULT = 'http://localhost:8000'

// External sites
export const IETF_URL = 'https://www.ietf.org/'
export const IETF_SEARCH_URL = 'https://www.ietf.org/search'
export const MAIL_ARCHIVE_URL = 'https://mailarchive.ietf.org/arch/'
export const SYSTEM_STATUS_URL = 'https://status.ietf.org'
export const BUG_REPORT_URL = 'https://github.com/ietf-tools/datatracker/issues/new/choose'
export const FONT_STYLESHEET_URLS = [
  'https://static.ietf.org/fonts/inter/import.css',
  'https://static.ietf.org/fonts/noto-sans-mono/import.css'
]

export const buildRfcPath = (number: number) => `/doc/rfc${number}/` as const

export const buildLoginRelativeUrl = (returnToRelativeUrl: string) =>
  `${LOGIN_PATH}?next=${encodeURIComponent(returnToRelativeUrl)}` as const

export const buildDocSearchRelativeUrl = (name: string) =>
  `${DOC_SEARCH_PATH}?name=${encodeURIComponent(name)}&rfcs=on&activedrafts=on&olddrafts=on` as const
