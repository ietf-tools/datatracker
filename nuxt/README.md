# Datatracker Nuxt

Nuxt front end that replaces Django templates route by route. See [PLAN.md](PLAN.md).

    nvm use
    npm install
    npm run dev

The dev server proxies Django requests to the origin set in `nuxt.config.ts`. `npm test` runs the unit tests and `npm run test:e2e` runs the browser tests. Neither needs a running Datatracker. `npm run parity:record` re-records the Django header baseline and does.
