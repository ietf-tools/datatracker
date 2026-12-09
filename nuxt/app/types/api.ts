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

import type {
  asciiSuggestionSchema,
  emailsChangeRequestSchema,
  emailsResponseSchema,
  externalResourceSchema,
  newEmailsResponseSchema,
  nomComStatusSchema,
  patchedProfileDetailsChangeRequestSchema,
  profileDetailsSchema,
  profileEmailSchema,
  profileLinksSchema,
  profileResponseSchema,
  profileRoleSchema,
  rolesChangeRequestSchema,
  rolesResponseSchema
} from '~/api/generated/zod.gen'

export type ProfileResponse = z.infer<typeof profileResponseSchema>
export type ProfileDetails = z.infer<typeof profileDetailsSchema>
export type ProfileDetailsRequest = z.input<typeof patchedProfileDetailsChangeRequestSchema>
export type ProfileEmail = z.infer<typeof profileEmailSchema>
export type ProfileRole = z.infer<typeof profileRoleSchema>
export type ProfileLinks = z.infer<typeof profileLinksSchema>
export type NomComStatus = z.infer<typeof nomComStatusSchema>
export type ExternalResource = z.infer<typeof externalResourceSchema>
export type AsciiSuggestion = z.infer<typeof asciiSuggestionSchema>
export type EmailsRequest = z.input<typeof emailsChangeRequestSchema>
export type EmailsResponse = z.infer<typeof emailsResponseSchema>
export type NewEmailsResponse = z.infer<typeof newEmailsResponseSchema>
export type RolesRequest = z.input<typeof rolesChangeRequestSchema>
export type RolesResponse = z.infer<typeof rolesResponseSchema>
