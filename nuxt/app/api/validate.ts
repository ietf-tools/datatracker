import type { z } from 'zod'

/** Thrown when data does not match its schema, so that a caller can tell drift from a network failure. */
export class ContractError extends Error {}

/**
 * Parses `data` with the generated schema and returns the parsed value, typed by the schema.
 * Logs each issue to the console and throws when the data does not match, so a response that
 * drifted from the contract fails where it is read and not later, where a wrong type would hide it.
 * Unknown keys are dropped.
 */
export const validateContract = <T extends z.ZodType>(schema: T, data: unknown, name: string): z.output<T> => {
  const result = schema.safeParse(data)
  if (result.success) {
    return result.data
  }
  for (const issue of result.error.issues) {
    console.error(`[api contract] ${name}: ${issue.path.join('.') || '(root)'}: ${issue.message}`)
  }
  throw new ContractError(`[api contract] ${name} does not match the schema`)
}
