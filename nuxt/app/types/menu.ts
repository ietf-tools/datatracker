import type { z } from 'zod'
import type { menuNodeSchema } from '~/api/generated/zod.gen'

/**
 * Menu tree node, inferred from the generated Zod schema. The generator cannot express recursion,
 * so `children` is restated. `label` is the text and `href` the link target. A node with
 * `children` and no `href` is a labelled group. Per-user items are appended to the node whose
 * `id` matches.
 */
export type MenuNode = Omit<z.infer<typeof menuNodeSchema>, 'children'> & { children?: MenuNode[] }

/** A node that links somewhere. Narrow to it with `isLink`. */
export type MenuLink = MenuNode & { href: string }

/** A node that is a labelled group of other nodes, and links nowhere. Narrow to it with `isGroup`. */
export type MenuGroup = Omit<MenuNode, 'href'> & { href?: undefined; children: MenuNode[] }
