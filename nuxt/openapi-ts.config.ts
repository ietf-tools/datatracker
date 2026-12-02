import { defineConfig } from '@hey-api/openapi-ts'

// Generates Zod schemas only, with no SDK. Types are inferred from the schemas. Input is the
// schema exported by Django (see ietf/api/urls_header.py).
export default defineConfig({
  input: './openapi/schema.json',
  output: { path: './app/api/generated' },
  plugins: [{ name: 'zod' }]
})
