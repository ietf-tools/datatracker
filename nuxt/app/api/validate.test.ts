import { afterEach, describe, expect, test, vi } from 'vitest'
import { z } from 'zod'
import { validateContract } from './validate'

const schema = z.object({ label: z.string(), href: z.string().optional() })

describe('validateContract', () => {
  afterEach(() => vi.restoreAllMocks())

  test('returns valid data untouched and logs nothing', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {})
    const data = { label: 'a', href: '/a' }
    expect(validateContract(schema, data, 'test')).toBe(data)
    expect(spy).not.toHaveBeenCalled()
  })

  test('logs each issue with the endpoint name and path, but still returns the data', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {})
    const data = { label: 5, extra: true }
    expect(validateContract(schema, data, 'site')).toBe(data)
    expect(spy).toHaveBeenCalledTimes(1)
    expect(String(spy.mock.calls[0]![0])).toContain('[api contract] site: label')
  })

  test('keeps unknown keys (does not return the parsed output)', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const data = { label: 'a', extra: 1 }
    expect(validateContract(schema, data, 'test')).toHaveProperty('extra', 1)
  })

  test('does not throw for non-object data', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    expect(() => validateContract(schema, null, 'test')).not.toThrow()
  })
})
