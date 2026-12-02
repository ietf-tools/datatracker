# Datatracker Nuxt

The Nuxt/Vue replacement for Django templates, migrated route by route. See [PLAN.md](PLAN.md) and
[plans/header.md](plans/header.md).

## Run

Django on `localhost:8000`, Nuxt on `localhost:8001` (`/api/` and the document search endpoint are
proxied to Django in dev):

    nvm use        # Node 24
    npm install
    npm run dev

## Scripts

| Script | Purpose |
|---|---|
| `npm test` | Unit tests (Vitest): design token contrast, menu helpers, API validation |
| `npm run test:e2e` | Playwright: axe (WCAG 2.2 AA), keyboard, reflow, SSR anonymity. Needs Django running. Set `PLAYWRIGHT_CHROMIUM_EXECUTABLE` to use an existing Chromium |
| `npm run typecheck` | Type check |
| `npm run tokens` | Regenerate `app/assets/css/tokens.css` from `design/tokens.ts` |
| `npm run tokens:derive` | Re-derive `design/bootstrap.json` from Datatracker's compiled Bootstrap CSS |
| `npm run api:generate` | Regenerate Zod schemas in `app/api/generated/` from `openapi/schema.json` |

## Accessibility

WCAG 2.2 AA is the baseline (see PLAN.md). The header is not fixed or sticky. Design tokens that
fail contrast in Bootstrap are overridden in `design/tokens.ts`, and `design/tokens.test.ts`
checks every declared foreground/background pair.
