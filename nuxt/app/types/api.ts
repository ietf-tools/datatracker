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

import type {
  zAsciiSuggestion,
  zEmailsChangeRequest,
  zEmailsResponse,
  zExternalResource,
  zNewEmailsResponse,
  zNomComStatus,
  zPatchedProfileDetailsChangeRequest,
  zProfileDetails,
  zProfileEmail,
  zProfileLinks,
  zProfileResponse,
  zProfileRole,
  zRolesChangeRequest,
  zRolesResponse
} from '~/api/generated/zod.gen'

export type ProfileResponse = z.infer<typeof zProfileResponse>
export type ProfileDetails = z.infer<typeof zProfileDetails>
export type ProfileDetailsRequest = z.input<typeof zPatchedProfileDetailsChangeRequest>
export type ProfileEmail = z.infer<typeof zProfileEmail>
export type ProfileRole = z.infer<typeof zProfileRole>
export type ProfileLinks = z.infer<typeof zProfileLinks>
export type NomComStatus = z.infer<typeof zNomComStatus>
export type ExternalResource = z.infer<typeof zExternalResource>
export type AsciiSuggestion = z.infer<typeof zAsciiSuggestion>
export type EmailsRequest = z.input<typeof zEmailsChangeRequest>
export type EmailsResponse = z.infer<typeof zEmailsResponse>
export type NewEmailsResponse = z.infer<typeof zNewEmailsResponse>
export type RolesRequest = z.input<typeof zRolesChangeRequest>
export type RolesResponse = z.infer<typeof zRolesResponse>
