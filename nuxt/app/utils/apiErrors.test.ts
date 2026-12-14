import { describe, expect, test } from 'vitest'
import { ContractError } from '../api/validate'
import { findFieldId, listFieldErrorMessages, listGeneralErrorMessages, hasErrorCode, parseApiErrors } from './apiErrors'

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

  test('reports a response that does not match its schema, and not a network error', () => {
    const items = parseApiErrors(new ContractError('[api contract] x does not match the schema'))
    expect(items).toHaveLength(1)
    expect(items[0]?.code).toBe('unexpected_response')
  })

  test('turns a missing or malformed body into one network error', () => {
    for (const error of [new Error('offline'), { data: null }, { data: { errors: [] } }, { data: { errors: [{ code: 'x' }] } }, 'oops']) {
      const items = parseApiErrors(error)
      expect(items).toHaveLength(1)
      expect(items[0]?.code).toBe('network_error')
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

  test('listFieldErrorMessages returns the messages of one field', () => {
    expect(listFieldErrorMessages(items, 'name')).toEqual(['Enter a name.'])
    expect(listFieldErrorMessages(items, 'plain')).toEqual([])
  })

  test('listGeneralErrorMessages returns messages for no field and for fields the form does not show', () => {
    expect(listGeneralErrorMessages(items, ['name', 'ascii', 'addresses'])).toEqual(['Something else.'])
    expect(listGeneralErrorMessages(items, ['name'])).toEqual(['Enter a valid address.', 'Something else.', 'Check it.'])
  })

  test('findFieldId matches a field and the entries of a list field', () => {
    const fieldIds = { name: 'details-name', addresses: 'new-email-0' }
    expect(findFieldId(fieldIds, 'name')).toBe('details-name')
    expect(findFieldId(fieldIds, 'addresses.1')).toBe('new-email-0')
    expect(findFieldId(fieldIds, 'names')).toBeUndefined()
    expect(findFieldId(fieldIds, 'ascii')).toBeUndefined()
    expect(findFieldId(fieldIds, null)).toBeUndefined()
  })

  test('hasErrorCode finds a code on a field', () => {
    expect(hasErrorCode(items, 'ascii', 'ascii_reconstructed')).toBe(true)
    expect(hasErrorCode(items, 'name', 'ascii_reconstructed')).toBe(false)
  })
})
