import { describe, expect, test } from 'vitest'
import { zGroupMenuResponse, zHomeResponse, zMyHeaderResponse, zProfileResponse, zSiteResponse } from '../app/api/generated/zod.gen'
import type { MenuNode } from '../app/types/menu'
import { mergeMenuItems } from '../app/utils/menu'
import groupMenu from './group-menu.json'
import home from './home.json'
import myAnonymous from './my-header.anonymous.json'
import myAd from './my-header.ad.json'
import profile from './profile.json'
import site from './site.json'

// site.json, group-menu.json, home.json and my-header.anonymous.json are captured from the endpoints.
// my-header.ad.json and profile.json are not captured, because the real endpoint needs a session.
const ids = (nodes: MenuNode[]): string[] => nodes.flatMap((n) => [...(n.id ? [n.id] : []), ...ids(n.children ?? [])])

describe('fixtures match the OpenAPI contract', () => {
  test('site.json', () => expect(zSiteResponse.safeParse(site).error?.issues ?? []).toEqual([]))
  test('group-menu.json', () => expect(zGroupMenuResponse.safeParse(groupMenu).error?.issues ?? []).toEqual([]))
  test('home.json', () => expect(zHomeResponse.safeParse(home).error?.issues ?? []).toEqual([]))
  test('my-header.anonymous.json', () => expect(zMyHeaderResponse.safeParse(myAnonymous).error?.issues ?? []).toEqual([]))
  test('my-header.ad.json', () => expect(zMyHeaderResponse.safeParse(myAd).error?.issues ?? []).toEqual([]))
  test('profile.json', () => expect(zProfileResponse.safeParse(profile).error?.issues ?? []).toEqual([]))
})

describe('fixtures agree with each other', () => {
  const siteIds = ids([...site.menu, site.user_menu] as MenuNode[])

  test('group-menu keys are ids of parent nodes in the site menu', () => {
    for (const key of Object.keys(groupMenu)) {
      expect(siteIds, key).toContain(key)
    }
  })

  test('per-user item keys are ids of nodes in the site menu', () => {
    for (const key of Object.keys(myAd.items)) {
      expect(siteIds, key).toContain(key)
    }
  })

  test('merging the AD items appends them to the Documents and Meetings menus', () => {
    const merged = mergeMenuItems(site.menu as MenuNode[], myAd.items as Record<string, MenuNode[]>)
    const labels = (id: string) => merged.find((n) => n.id === id)!.children!.map((c) => c.label)
    expect(labels('documents')).toContain('My tracked docs')
    expect(labels('meetings')).toContain('Request an interim meeting')
  })
})
