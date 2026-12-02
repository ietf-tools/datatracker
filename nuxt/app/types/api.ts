import type { z } from 'zod'
import type { zHomeResponse, zMyHeaderResponse, zSiteResponse } from '~/api/generated/zod.gen'
import type { MenuNode } from './menu'

// Types inferred from the generated Zod schemas (nuxt/openapi/schema.json). Only the recursive
// MenuNode fields are restated.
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

export type HomeResponse = z.infer<typeof zHomeResponse>
