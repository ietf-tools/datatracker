import { describe, expect, test } from 'vitest'
import { isGroup, isLink, mergeMenuItems } from './menu'

const menu = [
  { label: 'Documents', id: 'documents', children: [{ label: 'Search', href: '/doc/search/' }] },
  { label: 'Meetings', id: 'meetings', children: [{ label: 'Agenda', href: '/meeting/agenda/' }] }
]

describe('mergeMenuItems', () => {
  test('appends items to the node with the matching id and leaves others alone', () => {
    const merged = mergeMenuItems(menu, { documents: [{ label: 'My tracked docs', href: '/personal/me/' }] })
    expect(merged[0]?.children?.map((c) => c.label)).toEqual(['Search', 'My tracked docs'])
    expect(merged[1]?.children?.map((c) => c.label)).toEqual(['Agenda'])
  })

  test('does not mutate its input and ignores unknown ids', () => {
    mergeMenuItems(menu, { documents: [{ label: 'X', href: '/x' }], nope: [{ label: 'Y', href: '/y' }] })
    expect(menu[0]?.children).toHaveLength(1)
  })

  test('adds children to a node that had none', () => {
    const merged = mergeMenuItems([{ label: 'User', id: 'user' }], { user: [{ label: 'Sign out', href: '/out' }] })
    expect(merged[0]?.children).toHaveLength(1)
  })

  test('reaches nested nodes', () => {
    const nested = [{ label: 'Documents', children: [{ label: 'Manage', id: 'documents.manage', children: [] }] }]
    const merged = mergeMenuItems(nested, { 'documents.manage': [{ label: 'wg docs', href: '/g/' }] })
    expect(merged[0]?.children?.[0]?.children).toHaveLength(1)
  })
})

describe('isLink', () => {
  test('is a link only when it has an href', () => {
    expect(isLink({ label: 'a', href: '/a' })).toBe(true)
    expect(isLink({ label: 'a', children: [{ label: 'b', href: '/b' }] })).toBe(false)
    expect(isLink({ label: 'a' })).toBe(false)
  })
})

describe('isGroup', () => {
  test('is a group only when it has children and no href', () => {
    expect(isGroup({ label: 'a', children: [{ label: 'b', href: '/b' }] })).toBe(true)
    expect(isGroup({ label: 'a', href: '/a', children: [{ label: 'b', href: '/b' }] })).toBe(false)
    expect(isGroup({ label: 'a', href: '/a' })).toBe(false)
  })
})
