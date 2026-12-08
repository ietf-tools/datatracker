import type { z } from 'zod'
import type { homeResponseSchema, myHeaderResponseSchema, signOutSchema, siteResponseSchema } from '~/api/generated/zod.gen'
import type { MenuNode } from './menu'

// Types inferred from the generated Zod schemas (nuxt/openapi/schema.json). Only the recursive
// MenuNode fields are restated.
export type SiteResponse = Omit<z.infer<typeof siteResponseSchema>, 'menu' | 'user_menu' | 'footer'> & {
  menu: MenuNode[]
  user_menu: MenuNode
  footer: Omit<z.infer<typeof siteResponseSchema>['footer'], 'links'> & { links: MenuNode[] }
}

export type GroupMenuResponse = Record<string, MenuNode[]>

export type MyHeaderResponse = Omit<z.infer<typeof myHeaderResponseSchema>, 'user_menu' | 'items'> & {
  user_menu: MenuNode | null
  items: Record<string, MenuNode[]>
}

export type SignOut = z.infer<typeof signOutSchema>

export type HomeResponse = z.infer<typeof homeResponseSchema>
