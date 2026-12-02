# Replacing Django templates with Nuxt

## Goal

Django keeps the data model and the APIs. Nuxt renders the pages. Routes move from Django templates to Nuxt one at a time.

## Principles

- **Per-route rendering.** Django renders each page per request and is not a single-page app. A Cloudflare Worker can therefore select the renderer (Django or Nuxt) for each route.
- **Anonymous server render.** The HTML that Nuxt renders on the server is identical for every user, so shared caches can store it. User-specific data is fetched by the browser after load.
- **No runtime fallback.** A failing Nuxt route is fixed. It does not fall back to Django. To revert a route, remove it from the allowlist.
- **Hand-written serializers.** Each Django API response is built from an explicit serializer, so model fields and template context are never exposed by accident. The OpenAPI schema describes the responses. Nuxt generates Zod schemas from it and infers its TypeScript types from those.
- **WCAG 2.2 AA is the baseline.** Follow the existing Datatracker UX in general, but not where it is poor or fails WCAG. Fix those cases instead of reproducing them, and raise them for discussion.
- **Use Tailwind's default scales.** Use Tailwind's spacing, sizing, type, color and breakpoint scales. Avoid arbitrary values such as `w-[60px]`. Add a custom token only where no default works, and record the reason next to it. Current exceptions:
  - Breakpoints match Bootstrap's. A different header height or wrapping would shift the page when a user moves between Django and Nuxt pages.
  - Colors are a custom theme.
- **Code is the source of truth.** Do not copy code, constants, endpoint paths or response shapes into Markdown. Link to the file that defines them. Markdown records decisions, reasons and open questions.
- **Write plainly, for senior developers.** The readers know this subject well. Give them the information. Do not introduce or explain concepts they know, only ones that are abstract beyond senior level. Use short, direct, active sentences with one idea each. Name the file, function, standard or number. Use the accurate technical term. Do not use analogies, figurative or vague wording, or filler and intensifiers (*simply, just, essentially, ensure, robust, properly, leverage, note that*). Say why, and do not narrate what the code does or how it changed. Do not join two thoughts with a colon, semicolon or em dash. Use a colon only to introduce a list or a value. Do not hedge. If something is uncertain, say exactly what. Use one term per concept. This applies to comments, docs and commit messages.

## Architecture

**Routing.** A Cloudflare Worker in front of Django sends a request to Nuxt only if its route is on the allowlist. All other requests go to Django. Adding or removing a route from the allowlist moves it between renderers. Nuxt serves its build assets from a path that does not overlap Django's static URLs. Within Nuxt, links to Django-owned routes are plain anchors, not client-side navigation.

**Deployment.** Nuxt and Django deploy separately. They depend on each other only through the OpenAPI contract and the route allowlist.

**Stack.** Nuxt, TypeScript and Tailwind CSS, in `nuxt/`, separate from `client/`. Bootstrap is not used.

**APIs.** Django serves three kinds of response. The OpenAPI schema (`nuxt/openapi/schema.json`) lists the endpoints.

| Kind | Content | Caching |
|---|---|---|
| Global anonymous | Layout data shared by all pages (menu, footer) | Shared cache, long TTL |
| Route anonymous | The data for one route, in a single response | Shared cache, long TTL, purged on data change |
| Per-user | Data that depends on the signed-in user | Not stored by shared caches. Fetched by the browser |

Anonymous endpoints live under `/api/anon/v1/` and per-user endpoints under `/api/my/v1/`. The `/api/v1/` prefix belongs to Django's tastypie API and is not used for new endpoints. Where a per-user API already exists, use it instead of adding one.

The Nuxt server makes at most one request per route, plus the global anonymous request, and never forwards user cookies to Django. The browser calls Django on the same origin, so session cookies apply. The route-anonymous responses can later be served from a blob store.

**Per-user content in the header.** User-specific header controls are rendered hidden and occupy their layout space until the per-user response arrives. Each migrated route is audited for user-conditional template logic: role-gated sections, edit controls, CSRF tokens and flash messages.

## Visual parity

Django and Nuxt pages must have the same header height and wrapping, and a similar appearance. The Tailwind theme reproduces Bootstrap's breakpoints and colors. Playwright screenshot comparisons of the same URL rendered by each stack verify this, within a tolerance that is still to be set.

## Phases

- [ ] **1. Foundation.**
  - [x] Nuxt project and site layout (header, menu, footer, site status)
  - [x] Global anonymous and per-user APIs
  - [x] OpenAPI toolchain
  - [ ] Visual-diff harness
- [ ] **2. Routing.** Build the Worker and its allowlist. Validate it on a non-production test route.
- [ ] **3. Pilot: homepage.** First production route. Validates the layout, the anonymous and per-user split, and caching.
- [ ] **4. Cache invalidation.** Purge shared-cache entries when Django data changes, using a Datatracker-specific strategy.
- [ ] **5. Remaining routes.** Read-only routes first. Forms and POST flows last.

## Open items

- Cache TTLs and the purge mechanism (phase 4).
- Visual-diff tolerance.
- Versioning policy for the API contract, since Nuxt and Django deploy separately.
- Whether the Worker allowlist and Nuxt's list of Django-owned routes come from one source.
