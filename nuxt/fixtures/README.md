# Fixtures

Sample API responses for tests and for developing the Nuxt site without Django.

- `site.json`, `group-menu.json`, `my-header.anonymous.json`: captured from the real endpoints.
- `my-header.ad.json`: hand-written example of a signed-in Area Director (the real endpoint needs a session).

`fixtures.test.ts` validates every fixture against the Zod schemas generated from the OpenAPI
contract, so a fixture cannot drift from the contract. Re-capture after the endpoints change.
