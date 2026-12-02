# Incrementally Replacing Django Templates with Nuxt/Vue

## Goal

Django continues to own data and APIs. Nuxt/Vue progressively replaces Django templates as the rendering layer, one route at a time, with no big-bang migration.

## Principles

- **Per-route migration.** Django pages are not an SPA, so each route can move independently.
- **Anonymous server render, personalised client.** SSR output is identical for every user and therefore cacheable. User-specific content loads client-side.
- **No runtime fallback.** Errors in Nuxt routes are fixed, not masked by falling back to Django. Reverting a route means removing it from the allowlist.
- **Explicit contracts.** Django exposes hand-written, per-route serializers described by an OpenAPI schema. This prevents accidental data leaks and lets Nuxt generate Zod schemas, from which its TypeScript types are inferred.
- **Accessible by default; improve on Datatracker where it falls short.** Follow the existing Datatracker UX in general, but not dogmatically: many people find it poor, and it fails WCAG. The new site, including the header, must comply with WCAG, which is the baseline requirement. Where the existing UX is odd or wrong (for example, something marked up as a heading that is not one), fix it rather than reproduce it, and raise it for discussion.
- **Use Tailwind's scales.** Style with Tailwind's default spacing, sizing, type, color and breakpoint scales; avoid arbitrary values (`w-[60px]`, `max-h-[85dvh]`) and ad hoc constants. Add a custom token only where a default cannot do the job, and say why. Current exceptions: the breakpoints match Bootstrap's (a necessity, so the header height does not change, and the page does not reflow, when moving between Django and Nuxt pages), and the colors are a theme (`design/tokens.ts`).
- **Write plainly, for a skimming reader.** One idea per sentence, in short, direct, active sentences. Be specific: name the file, function, standard or number. State what the code cannot (why, constraints, spec references) and do not narrate what it does or how it changed. Cut filler and intensifiers (*simply, just, essentially, ensure, robust, properly, leverage, note that*). Use no analogies or figurative language. State the technical effect. Do not join two thoughts with a colon, semicolon or em dash. Use a colon only to introduce a list or a value. Do not hedge; if something is uncertain, say exactly what. Use one term per concept. This applies to code comments, docs and commit messages.

## Architecture

**Routing.** A Cloudflare Worker in front of Django serves a request from Nuxt only if the route is on an allowlist of Nuxt-owned routes. All other routes go to Django. Moving a route to or from Nuxt is a change to the allowlist. Nuxt uses a distinct assets path so its bundles never collide with Django static files. Within Nuxt, links to Django-owned routes are plain anchors, not client-side navigation.

**Deployment.** Nuxt is deployed separately from Django. The OpenAPI contract and the route allowlist are the points where the two couple.

**Stack.** Latest Nuxt, TypeScript, Tailwind CSS. A fresh codebase in `/nuxt/`, parallel to `client/`. No Bootstrap.

**Django APIs.** All tiers are hand-written serializers with an OpenAPI contract.

| Tier | Purpose | Example | Caching |
|---|---|---|---|
| Global anonymous | Site-wide layout data (menu, footer, site status) | `/api/anon/v1/_site.json` | Long-lived |
| Route anonymous | Aggregate data for one route, in a single request | `/api/anon/v1/ROUTE.json` | Long-lived, with a purge strategy |
| Per-user | Name, role-based menu items, bookmarks | Existing per-user APIs where they exist; new ones under `/api/my/v1/...` | Never shared, fetched client-side |

New endpoints live under `/api/anon/v1/` and `/api/my/v1/`. The `/api/v1/` prefix is reserved by Django's tastypie API and is not used for new APIs.

Nuxt's server render makes at most one data request per route (plus the cached global one) and never forwards user cookies to Django. Client requests are same-origin, so session cookies work. The route-anonymous tier can later move to a blobstore.

**Personalisation.** The client reserves space for the user-specific part of the header and keeps it hidden until per-user data arrives, so there is no layout shift and no logged-out flash. Each route is audited for user-conditional template logic: role-gated sections, edit controls, CSRF tokens and flash messages.

## Visual parity

Users should be able to move between Django and Nuxt pages without noticing. Because Nuxt does not use Bootstrap, parity means matching design tokens (color, spacing, typography, breakpoints) in Tailwind. It is verified by Playwright screenshot comparisons of the same URL rendered by each stack, within an agreed tolerance.

## Phases

- [ ] **1. Foundation.** Add `/nuxt/` and build the site layout (header, menu, footer, site status). Add the `_site.json` and per-user APIs, the OpenAPI toolchain and the visual-diff harness.
- [ ] **2. Routing.** Build the Worker with the route allowlist. Validate it on a non-production test route.
- [ ] **3. Pilot: homepage.** First production route. Proves the layout, the anonymous/personalised split and the caching model.
- [ ] **4. Cache invalidation.** Purge wiring from Django data changes to the cache, with a granular Datatracker-specific strategy.
- [ ] **5. Scale out.** Migrate read-only routes first. Forms and POST flows come last.

## Open items

- Cache TTLs and the purge mechanism (phase 4).
- Visual-diff tolerance.
- Homepage visibility: any parity gap will be noticed immediately.
- Contract versioning policy, given the separate deployments.
- Whether the Worker allowlist and Nuxt's list of Django-owned routes (for plain-anchor links) share one source.
