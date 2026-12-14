import { defineConfig } from '@hey-api/openapi-ts'

// Generates Zod schemas only, with no SDK. Types are inferred from the schemas. Input is the
// schema exported by Django (see ietf/api/urls_nuxt.py).
export default defineConfig({
  input: './openapi/schema.json',
  output: { path: './app/api/generated' },
  plugins: [
    {
      name: 'zod',
      // Schemas are named in camelCase with the suffix Schema, such as profileDetailsSchema.
      definitions: { name: '{{name}}Schema', case: 'camelCase' },
      requests: {
        body: { name: '{{name}}BodySchema', case: 'camelCase' },
        query: { name: '{{name}}QuerySchema', case: 'camelCase' },
        path: { name: '{{name}}PathSchema', case: 'camelCase' },
        headers: { name: '{{name}}HeadersSchema', case: 'camelCase' }
      },
      responses: { name: '{{name}}ResponseSchema', case: 'camelCase' }
    }
  ]
})
