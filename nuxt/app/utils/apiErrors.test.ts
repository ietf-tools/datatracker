import { describe, expect, test } from 'vitest'
import { errorsFor, generalErrors, hasCode, parseApiErrors } from './apiErrors'

const failure = (errors: unknown[]) => ({ data: { type: 'validation_error', errors } })

describe('parseApiErrors', () => {
  test('reads field errors from the standardized body', () => {
    const items = parseApiErrors(failure([{ code: 'required', detail: 'This field is required.', attr: 'name' }]))
    expect(items).toEqual([{ attr: 'name', code: 'required', detail: 'This field is required.' }])
  })

  test('reads an error that belongs to no field', () => {
    const items = parseApiErrors({ data: { type: 'client_error', errors: [{ code: 'permission_denied', detail: 'CSRF Failed', attr: null }] } })
    expect(items).toEqual([{ attr: null, code: 'permission_denied', detail: 'CSRF Failed' }])
  })

  test('turns a missing or malformed body into one network error', () => {
    for (const error of [new Error('offline'), { data: null }, { data: { errors: [] } }, { data: { errors: [{ code: 'x' }] } }, 'oops']) {
      const items = parseApiErrors(error)
      expect(items).toHaveLength(1)
      expect(items[0]!.code).toBe('network_error')
    }
  })
})

describe('error helpers', () => {
  const items = parseApiErrors(
    failure([
      { code: 'blank', detail: 'Enter a name.', attr: 'name' },
      { code: 'invalid', detail: 'Enter a valid address.', attr: 'addresses.1' },
      { code: 'error', detail: 'Something else.', attr: null },
      { code: 'ascii_reconstructed', detail: 'Check it.', attr: 'ascii' }
    ])
  )

  test('errorsFor returns the messages of one field', () => {
    expect(errorsFor(items, 'name')).toEqual(['Enter a name.'])
    expect(errorsFor(items, 'plain')).toEqual([])
  })

  test('generalErrors returns messages for no field and for fields the form does not show', () => {
    expect(generalErrors(items, ['name', 'ascii', 'addresses'])).toEqual(['Something else.'])
    expect(generalErrors(items, ['name'])).toEqual(['Enter a valid address.', 'Something else.', 'Check it.'])
  })

  test('hasCode finds a code on a field', () => {
    expect(hasCode(items, 'ascii', 'ascii_reconstructed')).toBe(true)
    expect(hasCode(items, 'name', 'ascii_reconstructed')).toBe(false)
  })
})
