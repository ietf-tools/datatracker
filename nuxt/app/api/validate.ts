import type { z } from 'zod'

/**
 * Checks `data` against the schema generated from Django's OpenAPI contract, logging any mismatch
 * to the console so developers notice contract drift. Never throws and never alters the data: the
 * original response is returned whatever the outcome (Zod's parsed output would strip unknown keys).
 */
export const validateContract = <T extends z.ZodType>(schema: T, data: unknown, name: string): z.input<T> => {
  const result = schema.safeParse(data)
  if (!result.success) {
    for (const issue of result.error.issues) {
      console.error(`[api contract] ${name}: ${issue.path.join('.') || '(root)'}: ${issue.message}`)
    }
  }
  return data as z.input<T>
}
