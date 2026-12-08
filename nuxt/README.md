# Datatracker Nuxt

Nuxt front end that replaces Django templates route by route. See [PLAN.md](PLAN.md) for the plan and [CODING_STANDARDS.md](CODING_STANDARDS.md) for the coding rules.

    npm install
    npm run dev

The dev server proxies Django requests to the origin set in `nuxt.config.ts`. `npm test` runs the unit tests, the type check and the browser tests. They are also available separately as `npm run test:unittests`, `npm run test:types` and `npm run test:e2e`. None of them needs a running Datatracker.

The browser tests need the Chromium build that the installed Playwright version pins. Install it with `npx playwright install chromium`. Other builds render text a little differently, and tests that measure element boxes can then fail. Set `PLAYWRIGHT_CHROMIUM_EXECUTABLE` only for a machine that cannot install it, and expect those tests to differ there.
