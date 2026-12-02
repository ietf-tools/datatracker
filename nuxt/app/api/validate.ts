import type { z } from 'zod'

/**
 * Validates `data` against the generated schema and logs each issue to the console. Never throws.
 * Returns the original data, because the parsed output strips unknown keys.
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
