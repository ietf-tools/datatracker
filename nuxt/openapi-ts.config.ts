import { defineConfig } from '@hey-api/openapi-ts'

// Generates Zod schemas only (no SDK, no separate TypeScript types: types are inferred from the
// schemas). Input is the schema exported by Django, see openapi/README.md.
export default defineConfig({
  input: './openapi/schema.json',
  output: { path: './app/api/generated' },
  plugins: [{ name: 'zod' }]
})
