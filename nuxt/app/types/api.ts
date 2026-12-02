// TEMPORARY hand-written shapes. Replaced by types inferred from the generated Zod schemas
// (see the API layer work) once nuxt/openapi/schema.json exists.
import type { MenuNode } from './menu'

export type SiteResponse = {
  menu: MenuNode[]
  user_menu: MenuNode
  footer: {
    links: MenuNode[]
    version: string
    patch: string
    branch: string
    git_hash: string
    bugreport_email: string | null
  }
}

export type GroupMenuResponse = Record<string, MenuNode[]>

export type MyHeaderResponse = {
  authenticated: boolean
  username: string | null
  display_name: string | null
  items: Record<string, MenuNode[]>
  sign_out?: { action: string; csrf_token: string } | null
}
