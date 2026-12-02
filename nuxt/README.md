# Datatracker Nuxt

Nuxt front end that replaces Django templates route by route. See [PLAN.md](PLAN.md).

    nvm use
    npm install
    npm run dev

The dev server proxies Django requests to the origin set in `nuxt.config.ts`. `npm test` runs the unit tests. `npm run test:e2e` needs Django running.
