# Plan: Datatracker header, menu and footer in Nuxt

Scope: replace `ietf/templates/base.html` chrome (status banner, navbar, menus, footer) with a Nuxt layout. Page bodies are out of scope. Findings below come from reading the templates and from measuring the running Django site with Playwright (computed styles, 6 viewport widths, light and dark).

## 1. Template inputs: anonymous vs per-user

### Anonymous (server-rendered, cacheable)

| Input | Source today | Used for |
|---|---|---|
| `server_mode` (production vs other) | context processor | Navbar tint (`danger-subtle` if non-production, else `secondary-subtle`); brand suffix `δ`; Sign in button color (`warning` production, else `info`); footer debug block |
| Group parents (areas, IRTF, IAB, IETF LLC, RFC Editor) with short names and `menu_url` | `wg_menu` tag (module-level queryset) | Groups menu, "By area/parent" |
| Group types and RSOC group | `active_groups_menu` tag | Groups > Other children |
| Per-parent group lists | `GET /group/groupmenu.json` (anonymous, 19 KB, `max-age=1800`), fetched by `ietf.js` | Groups flyouts. Fetched client-side in Nuxt too (dropdown-only) |
| Static menu links (about 60) | `{% url %}` reverses in `menu.html` | Documents, Meetings, Other, Groups |
| `version_num`, `patch`, `branch`, `git_hash`, `bugreport_email` | `revision_info` | Footer |
| `python_version`, `django_version` | `revision_info` | Footer, non-production only |
| Latest site status | `GET /status/latest.json` (anonymous) | Status banner |
| Fonts host `settings.STATIC_IETF_ORG` | settings | Inter and Noto Sans Mono stylesheets |

### Per-user (client-side)

| Input | Gate | Used for |
|---|---|---|
| authenticated, `user.username` (before `@`) | `user.is_authenticated` | User menu label ("User" when anonymous); Sign in button shown only when anonymous |
| `user.person.name` | authenticated | "Public profile page" link |
| `user.username` | authenticated | Documents > "My tracked docs" link |
| Role flags | `has_role` | AD or Secretariat: RFC status changes. AD: "AD dashboard" block, with link keyed by `person.full_name_as_key`. Secretariat: "IETF secretariat" block. Reviewer: My reviews. Secretariat, IAB, Liaison Manager or Liaison Coordinator: other-SDO list. LLC Staff: Annual report inputs |
| Authenticated | | Statistics > Reviews |
| `user\|docman_groups` | WG Chair, RG Chair | Documents > Manage (per-group links) |
| `user\|managed_review_groups` | Review Team Secretary | Documents > Review Teams |
| `user\|active_nomcoms` | any authenticated user | Documents > NomComs |
| `user\|matman_groups` | | Meetings > Manage |
| `user\|can_request_interim` | | Meetings > Request an interim meeting |
| CSRF token | | Sign out form (POST) |
| Current URL | | Sign in `?next=` (includes the `/accounts/logout` special case) |
| `request.COOKIES.left_menu == "on"` | cookie | Optional left-hand menu layout (default `off`) |
| `messages` | session | Flash messages above page content |
| `localStorage`: dismissed status ids, `theme` | browser | Status dismissal, dark/light |

Layout shift: personalised items sit inside closed dropdowns, so they cause no shift. Only two top-bar items do: the Sign in button (anonymous only) and the user-menu label width. Nuxt reserves space for that right-hand region and keeps it hidden until `/api/my/v1/header.json` returns, so there is no shift and no logged-out flash.

Dropped in Nuxt (no equivalent needed): `traceparent` meta, analytics hooks (`analytical_*`), SQL debug block, `vite_*` tags, `select2`/jQuery. Left for decision: analytics (§6).

### Existing APIs we can reuse

- `/group/groupmenu.json`, `/status/latest.json`, `/doc/select2search/document/all/?q=` (document search, anonymous).
- No existing endpoint returns the current user, their roles or their menu groups. All per-user data below needs new `/api/my/v1/` endpoints.

## 2. Design tokens (measured; Bootstrap 5.3.8 with a custom font)

### Breakpoints

Bootstrap `sm 576`, `md 768`, `lg 992`, `xl 1200`, `xxl 1400`. Tailwind defaults differ (640, 768, 1024, 1280, 1536), so override in `@theme`: `--breakpoint-sm: 36rem; --breakpoint-md: 48rem; --breakpoint-lg: 62rem; --breakpoint-xl: 75rem; --breakpoint-2xl: 87.5rem`.

Header behavior by breakpoint (measured):

| Width | Behavior |
|---|---|
| < 576 | Toggler, no search, Sign in hidden below `sm` |
| 576-767 | Toggler, search hidden, Sign in visible |
| 768-991 | Toggler, search visible |
| ≥ 992 (`lg`) | Menus expanded, hover opens nested menus. At exactly 992 the bar wraps to two rows (78px): an existing quirk we should not copy |
| ≥ 1200 (`xl`) | "Report a bug" link shown in the bar |

### Dimensions (all expressible with Tailwind spacing; nothing needs a fixed height)

| Element | Value | Tailwind |
|---|---|---|
| Navbar vertical padding | 8px | `py-2` |
| Container side padding | 12px | `px-3` |
| Navbar height | 59px (result, not a rule) | derived |
| Brand | 20px text, 5px vertical padding, 16px right margin | `text-xl py-[5px] mr-4` (5px is not on Tailwind's scale; `py-1` is 4px) |
| Logo | 60px wide, height auto | `w-[60px] h-auto` |
| Nav link | 8px padding, 16px text | `p-2 text-base` |
| Buttons and inputs | 38px tall: 6px/12px padding, 1px border, 24px line height | `py-1.5 px-3 border leading-6` |
| Radius | 6px | `rounded-md` |
| Dropdown | min-width 160px, 8px vertical padding, 1px border, radius 6px | `min-w-40 py-2 border rounded-md` |
| Dropdown item | 4px/16px padding (32px tall) | `py-1 px-4` |
| Dropdown header | 14px text, 8px/16px padding | `text-sm py-2 px-4` |
| Divider | 8px vertical margin | `my-2` |
| Footer | 48px vertical padding, links `p-4` (16px), small text 14px | `py-12`, `p-4`, `text-sm` |
| Body | 16px, line height 1.5 (24px) | set `line-height: 1.5` in base. Tailwind's `text-xl` and others carry their own line heights, so set `leading-normal` explicitly to match Bootstrap |

The Django header is `position: fixed` with `body { padding-top: 60px }` and `scroll-padding-top: 60px`. In Nuxt the header is not fixed or sticky: it sits in normal flow and scrolls away with the page. A fixed header can obscure focused elements (WCAG 2.4.11 Focus Not Obscured) and consumes viewport height at high zoom and on small screens (1.4.10 Reflow). It also removes the hardcoded height and the need for any `padding-top` or `scroll-padding-top` offset.

### Colors (measured; define as tokens with light and dark values, not raw hex in components)

| Token | Light | Dark |
|---|---|---|
| Body text | `#212529` | `#dee2e6` |
| Body background | `#ffffff` | `#212529` |
| Link | `#0d6efd` | `#6ea8fe` |
| Border | `#dee2e6` | `#495057` |
| Nav bar (non-production) | `#f8d7da` | `#2c0b0e` |
| Nav bar (production) | `#e2e3e5` | `#161719` (Bootstrap defaults, **to verify**: measured server is non-production) |
| Nav link | `rgba(0,0,0,.65)` | `rgba(255,255,255,.65)` |
| Footer background | `#fcfcfd` | `#1a1d20` |
| Muted text | `rgba(33,37,41,.75)` | `rgba(222,226,230,.75)` |
| Dropdown header text | `#6c757d` | `#6c757d` |
| Dropdown border | `rgba(0,0,0,.176)` | `rgba(255,255,255,.15)` |
| Danger (bug link, `δ`) | `#dc3545` | `#dc3545` |
| Sign in button | `#0dcaf0` (info, non-production), `#ffc107` (warning, production), black text | same |

Dark mode: Django sets `data-bs-theme` on `<html>` from `localStorage.theme` (`auto`, `light`, `dark`) with a blocking inline script to avoid flicker. In Nuxt: an inline head script does the same, and Tailwind uses `@custom-variant dark (&:where([data-theme=dark], [data-theme=dark] *))` (or keep the attribute name `data-bs-theme` so both stacks agree).

Fonts: Inter and Noto Sans Mono from `STATIC_IETF_ORG/fonts/*/import.css`, same as Django. Logo SVGs: `ietf/static/images/ietf-logo-nor(-white).svg`; light and dark variants switch via `dark:` classes.

## 3. APIs to build in Django

Hand-written serializers, in the OpenAPI schema (drf-spectacular is already mounted at `/api/schema/`).

1. **`GET /api/anon/v1/_site.json`** (global anonymous, long-lived): `{ server_mode, menu: {…}, footer: { version, patch, branch, git_hash, bugreport_email, python_version?, django_version? }, fonts_base_url }`. `menu` is the anonymous tree (labels and URLs from `reverse()`), including group parents and "Other" types. Excludes everything in the per-user table.
2. **`GET /api/anon/v1/group-menu.json`**: per-parent group lists. Used only inside the Groups dropdown, so it is fetched client-side on demand and is not part of the SSR payload. Wraps or replaces `/group/groupmenu.json` (19 KB, anonymous), which stays for the Django pages.
3. **`GET /api/my/v1/header.json`** (per-user, never cached, 401 or `{authenticated: false}` for anonymous): `{ authenticated, username, display_name, person_name, roles: […], tracked_docs_url, docman_groups, review_groups, nomcoms, matman_groups, can_request_interim, ad_dashboard_key, csrf_token? }`. One aggregate request, not ten.
4. Reuse `/status/latest.json` and `/doc/select2search/...` unchanged.

Tests: per-endpoint contract tests plus an assertion that anonymous endpoints contain no user-dependent data (same response with and without a session cookie).

## 4. Nuxt work

- Layout `default.vue` (`SiteStatus`, `SiteHeader`, `SiteFooter`); replace the placeholders.
- Reka UI: `NavigationMenu` for the main nav (flattened panels, disclosure pattern), `DropdownMenu` for the User menu, `Dialog` containing an `Accordion` for the mobile menu (as Red does), and a small `Combobox` or hand-built list for document search (debounce 250ms, min 2 chars, Enter goes to `/doc/search/?name=…&rfcs=on&activedrafts=on&olddrafts=on`).
- Composables: `useSite()` (SSR, from `_site.json`), `useMyHeader()` (client-only fetch), theme.
- Icons: replace `bootstrap-icons` (`bi-bug`) with inline SVG or an Iconify subset.
- No-JS fallback: a `<noscript>` iframe pointing at a Nuxt-rendered route that lists all menu links (decision 3). Open proposal: an inline `<noscript>` list instead, as Red does; group parents already link to server-rendered Django pages (`/wg/`, `/rg/`, `/program/`), so the client-fetched group lists would not be needed.
- Menu rendering is driven by data: the tree from `_site.json`; per-user items from `/api/my/v1/header.json`, appended to the `children` of the node with the matching `id`.
- Menu node (recursive, rendered to a limited depth; WCAG/ARIA terms): `MenuNode = { label: string; href?: string; children?: MenuNode[]; id?: string }`. Section labels are nodes with `children`, rendered as labelled groups, not headings. Dividers are dropped. Per-user API returns `{ [id]: MenuNode[] }`.

## 5. Phases

1. Tokens: breakpoints, colors, spacing in `@theme`; dark mode mechanism; fonts.
2. `_site.json` and `group-menu.json` endpoints with schema and tests.
3. Static header and footer rendered from `useSite()`, anonymous view only. Visual diff against Django at the six widths, both schemes.
4. `/api/my/v1/header.json` and the personalised parts (user menu, role items, Sign in button).
5. Mobile collapse, document search, status banner.
6. Visual-diff and accessibility pass (keyboard navigation, focus, skip link).

## 6. Decisions

1. Menu authorship: Django serves the whole anonymous menu tree (URLs from `reverse()`).
2. Per-user items are `MenuNode` lists keyed by node `id` and appended to that node's `children`. Details (placement, panel layout for Groups) to be refined while prototyping.
3. No-JS menu: a Nuxt-rendered route, loaded in a `<noscript>` iframe, listing all menu links. (Open proposal, not decided: an inline `<noscript>` list as Red does, since group parents already link to server-rendered Django pages.)
4. `left_menu` cookie layout: carried over, client-only. Menus use Reka UI and follow WCAG guidance. We do not reproduce Django's hover behavior exactly.
5. Flash messages (`messages`): deferred; to be handled client-side in JS.
6. Analytics: deferred. Django currently injects a Matomo snippet (see notes below).
7. Navbar wrap between 992px and about 1048px: match Django.
8. Non-production tint and `δ`: dropped.
9. Logos: own copies in `nuxt/public/`.
10. Mobile nav: Reka `Dialog` with `Accordion`, as in Red (`~/Code/red/website/app/components/HeaderNavMobile.vue`). Keep it links-only; Red needed custom arrow-key handling because of nested radio/checkbox groups.
11. Sign out: a plain `<form method="post">` to Django's logout URL with the CSRF token from `/api/my/v1/header.json`.
12. Header is not fixed or sticky (accessibility).

### Analytics notes (from the production homepage)

`analytical_*` renders one inline snippet near the end of `<body>`, from django-analytical. It loads Matomo from `analytics.ietf.org` (site id 7) with `disableCookies`, `trackPageView` and `enableLinkTracking`, plus a `<noscript>` tracking-pixel `<img>`. It has no connection to the header. The Cloudflare script at the bottom of the page is injected by Cloudflare, not Django.

## 7. Code approach (decided)

- Main nav uses Reka `NavigationMenu` (disclosure pattern) with nested flyouts flattened into panels; User menu uses `DropdownMenu`. Follow WCAG 1.4.13, 2.1.1 and 2.5.8.
- OpenAPI schema is exported by Django (`manage.py spectacular`) into a committed file, with a CI check that it is current.
- `@hey-api/openapi-ts` (exact version pinned), Zod plugin only, generates Zod schemas. Types come from `z.infer`; no separate type generator and no generated SDK.
- A small hand-written fetch helper pairs each endpoint with its schema, runs `safeParse`, logs issues to the console (server and client) and returns the original data. It never throws on a validation mismatch.
- Build Nuxt against hand-written fixtures first, validated against the Zod schemas, while the Django endpoints are written in parallel.
- Design tokens are derived by script from Bootstrap's compiled CSS.
- Visual-diff tests live in `nuxt/` and may later be deleted.
- Fetching: SSR via `runtimeConfig.apiBase` with no cookies forwarded; per-user and group-menu data client-side; a test asserts SSR HTML is identical with and without a session cookie.
- Components under `app/components/site/`; Reka primitives wrapped in thin `ui/` components. `AppLink` renders `<NuxtLink>` for Nuxt-owned routes, `<a>` otherwise.

## 8. WCAG audit of the current Datatracker header

Guiding principle: WCAG is the baseline and the new header must comply (see `nuxt/PLAN.md`). We improve on Datatracker rather than copy its faults.

Confirmed (axe 4.x scan of the running site, plus DOM probes):

- **Contrast (1.4.3 AA):** footer links `#0d6efd` on `#fcfcfd` are 4.38:1. Dark-mode dropdown headers `#6c757d` on `#212529` are 3.28:1. "Report a bug" red is 3.39:1 (light) and 3.99:1 (dark). Our tokens must clear 4.5:1 for text.
- **Landmarks:** the `<nav>` has no `aria-label`; with the left menu enabled there are two unlabelled navs.
- **Document search:** the input has no `role="combobox"`, `aria-expanded` or `aria-autocomplete`; the results list has no role. Screen readers are not told about results or the highlighted option (4.1.2, 4.1.3).
- **Logo:** `alt="IETF Logo"` next to the visible text "Datatracker" is redundant; should be decorative.
- **Toggles:** top-level toggles are `<a href="#" role="button">`; should be real buttons.

Probable, not yet verified:

- **Hover-only flyouts:** nested menus (IESG, Statistics, List subscriptions, Groups parents) open via CSS `:hover` only, which would fail keyboard operability (2.1.1). The keyboard probe timed out before confirming.

From reading the templates:

- Document search is hidden entirely below 768px.
- "Report a bug" opens a new tab with no warning.
- Decorative icon (`bi-bug`) is not hidden from assistive technology.

Not audited: status banner (Naive UI notification), mobile menu behavior, focus management.

## 9. Datatracker UX oddities (for discussion)

- **Duplicates:** "Report a bug" appears three times (navbar, Other menu, footer); "System status" in Other and the footer; "NomComs" in Documents (members) and Other (public); "Search" in Documents duplicates the search box.
- **Redundant sub-headers:** "Upcoming meetings" is a header over one link also called "Upcoming meetings"; "Past meetings" is a header over two links.
- **Confusing names:** "Other" is both a top-level menu and a Groups submenu; "Request a session" next to "Session requests".
- **Misfiled items:** the User menu is named "User" when anonymous and holds "List subscriptions"; "Preferences" and "Password reset" sit with sign-in actions.
- **Menu bloat:** Documents carries RFC streams, Subseries, IESG, Manage and Review Teams.
- **Section labels:** `dropdown-header` items and bold `span`s in the left menu are styled text, not grouped semantically.
