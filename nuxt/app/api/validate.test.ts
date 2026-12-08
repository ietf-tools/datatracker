import { afterEach, describe, expect, test, vi } from 'vitest'
import { z } from 'zod'
import { validateContract } from './validate'

const schema = z.object({ label: z.string(), href: z.string().optional() })

describe('validateContract', () => {
  afterEach(() => vi.restoreAllMocks())

  test('returns the parsed data and logs nothing', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {})
    expect(validateContract(schema, { label: 'a', href: '/a' }, 'test')).toEqual({ label: 'a', href: '/a' })
    expect(spy).not.toHaveBeenCalled()
  })

  test('logs each issue with the endpoint name and path, then throws', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {})
    expect(() => validateContract(schema, { label: 5, extra: true }, 'site')).toThrow('[api contract] site does not match the schema')
    expect(spy).toHaveBeenCalledTimes(1)
    expect(String(spy.mock.calls[0]?.[0])).toContain('[api contract] site: label')
  })

  test('drops unknown keys', () => {
    expect(validateContract(schema, { label: 'a', extra: 1 }, 'test')).toEqual({ label: 'a' })
  })

  test('throws for non-object data', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    expect(() => validateContract(schema, null, 'test')).toThrow()
  })
})
