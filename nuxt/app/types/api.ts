import type { z } from 'zod'
import type { zMyHeaderResponse, zSiteResponse } from '~/api/generated/zod.gen'
import type { MenuNode } from './menu'

// Types inferred from the Zod schemas generated from Django's OpenAPI contract
// (nuxt/openapi/schema.json). Only the recursive MenuNode fields are restated.
export type SiteResponse = Omit<z.infer<typeof zSiteResponse>, 'menu' | 'user_menu' | 'footer'> & {
  menu: MenuNode[]
  user_menu: MenuNode
  footer: Omit<z.infer<typeof zSiteResponse>['footer'], 'links'> & { links: MenuNode[] }
}

export type GroupMenuResponse = Record<string, MenuNode[]>

export type MyHeaderResponse = Omit<z.infer<typeof zMyHeaderResponse>, 'user_menu' | 'items'> & {
  user_menu: MenuNode | null
  items: Record<string, MenuNode[]>
}
