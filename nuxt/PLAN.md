# Replacing Django templates with Nuxt

## Goal

Django keeps the data model and the APIs. Nuxt renders the pages. Routes move from Django templates to Nuxt one at a time.

## Principles

- **Per-route rendering.** Django pages are not a single-page app, so the Cloudflare Worker can select the renderer (Django templates or Nuxt) per route.
- **Anonymous server render.** The HTML that Nuxt renders on the server MUST be identical for every user, so shared caches can store it. The browser MUST fetch user-specific data after load.
- **No runtime fallback.** A failing Nuxt route MUST be fixed. It MUST NOT fall back to Django. To revert a route, remove it from the allowlist.
- **Explicit serializers.** Each Django API response MUST be built from an explicit serializer, so model fields and template context are never exposed by accident. The OpenAPI schema describes the responses. Nuxt generates Zod schemas from it and infers its TypeScript types from those.
- **WCAG 2.2 AA is the baseline.** The site MUST meet WCAG 2.2 AA. It SHOULD follow the existing Datatracker UX, except where that UX is poor or fails WCAG. Fix those cases instead of reproducing them, and raise them for discussion.
- **Code follows the rules in [CODING_STANDARDS.md](CODING_STANDARDS.md).** They cover structure, framework use, types, errors, naming, tests and writing.

## Architecture

**Routing.** A Cloudflare Worker in front of Django sends a request to Nuxt only if its route is on the allowlist. All other requests go to Django. Adding or removing a route from the allowlist moves it between renderers. Nuxt's build assets MUST NOT be served from a path that overlaps Django's static URLs. Within Nuxt, links to Django-owned routes MUST be plain anchors, not client-side navigation.

**Deployment.** Nuxt and Django deploy separately. They depend on each other only through the OpenAPI contract and the route allowlist.

**Stack.** Nuxt, TypeScript and Tailwind CSS, in `nuxt/`, separate from `client/`. Bootstrap is not used.

**APIs.** Django serves three kinds of response. The OpenAPI schema (`nuxt/openapi/schema.json`) lists the endpoints.

| Kind | Content | Caching |
|---|---|---|
| Global anonymous | Layout data shared by all pages (menu, footer) | Shared cache, long TTL |
| Route anonymous | The data for one route, in a single response | Shared cache, long TTL, purged on data change |
| Per-user | Data that depends on the signed-in user | Not stored by shared caches. Fetched by the browser |

New anonymous endpoints MUST live under `/api/anon/v1/` and new per-user endpoints under `/api/my/v1/`. The `/api/v1/` prefix belongs to Django's tastypie API and MUST NOT be used for new endpoints. Where a per-user API already exists, it SHOULD be used instead of adding one.

An endpoint that serves one route SHOULD mirror that route's path under its namespace, so the endpoint for a page is found from the page's URL. Its subpaths cover that page's sections. An endpoint that several routes use SHOULD instead be named for its data. Layout data such as the menu is an example.

The Nuxt server caches the global anonymous response in memory, with the expiry policy set in `nuxt.config.ts`, so most renders do not request it. It SHOULD make at most one other request per route, and MUST NOT forward user cookies to Django. The browser calls Django on the same origin, so session cookies apply. The route-anonymous responses can later be served from a blob store.

**Per-user writes.** Each write endpoint covers one section of a page, as the Django form does. It MUST be described in the OpenAPI schema and MUST return the standardized machine-readable errors. Validation and side effects MUST live in functions that both the Django view and the API call, so the two cannot diverge while both exist. Nuxt MUST NOT drive a Django view that renders HTML or redirects, because its errors and results are not machine-readable. Such a view gets a JSON endpoint beside it, and both call the same functions. An existing API that is unrouted or covers only part of a page SHOULD be reused for the parts it covers. Its serializers, permissions and models SHOULD be extended, and the rules MUST NOT be written a second time. The browser sends the CSRF token in a request header.

**Authwall.** A page that needs a signed-in user uses the `auth` layout. Its authwall checks the session in the browser, so the server-rendered shell is identical for every user. A signed-out visitor sees a message and a link to sign in, and `next` returns them to the page. Such a page MAY require JavaScript.

**Route audit.** Each migrated route MUST be audited for user-conditional template logic: role-gated sections, edit controls, CSRF tokens and flash messages.

## Visual parity

Django and Nuxt pages each render their own header. The header MUST NOT shift when a user moves between them. The Nuxt header MUST have the same size, the same wrapping at every viewport width, and the same controls in the same order and places as the Django header. It MAY deviate only where WCAG requires. Users learn where the controls are, so controls MUST NOT be added, removed or rearranged. Colors MAY differ where WCAG requires.

The header MUST be fixed to the top of the viewport, as in Django, and the page MUST be offset by the same amount so that content and focused elements are not covered. Django never deviates from this, and neither does Nuxt. One deviation is required by WCAG. Django does not cap the height of its top-level menus, so their lower links cannot be reached at short viewports. The Nuxt menu panels MUST scroll within the available height.

Page content MAY depart from Django to fix UX problems.

## Phases

- [x] **1. Foundation.**
  - [x] Nuxt project and site layout (header, menu, footer, site status)
  - [x] Global anonymous and per-user APIs
  - [x] OpenAPI toolchain
- [ ] **2. Routing.** Build the Worker and its allowlist. Validate it on a non-production test route.
- [ ] **3. Pilot: homepage.**
  - [x] Home page and its API
  - [ ] Served from Nuxt in production (needs phase 2 and the deployment)
  - [ ] Cache headers set and verified for the server-rendered page
- [ ] **4. Cache invalidation.** Purge shared-cache entries when Django data changes, using a Datatracker-specific strategy.
- [ ] **5. Remaining routes.** Read-only routes first. Forms and POST flows last.
- [x] **6. Read/write prototype: profile page.** Personal details, email addresses with the add-email dialog, and role emails. Sign-in, external resources and NomCom volunteering stay in Django and are linked.
  - [x] Authwall layout and component
  - [x] Profile read endpoint
  - [x] Section write endpoints with shared validation and standardized errors
  - [x] OpenAPI export, Zod schemas and CSRF handling
  - [x] Dev proxy `Origin` rewrite for API writes
  - [x] Nuxt page: sections, add-email dialog, accessible error handling
  - [x] API and page tests, with stateful route handlers for the browser tests

## Open items

- Cache TTLs and the purge mechanism (phase 4).
- Versioning policy for the API contract, since Nuxt and Django deploy separately.
- Whether the Worker allowlist and Nuxt's list of Django-owned routes come from one source.
